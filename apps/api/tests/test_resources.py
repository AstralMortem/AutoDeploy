"""Provisioning against the real services (make test-services)."""

import gzip
import subprocess
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from redis.asyncio import Redis
from redis.exceptions import NoPermissionError

from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.resources.core.application.services import linked_variables
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.settings import ServicesStatus, ServiceStatus
from autodeploy.resources.infrastructure.providers import get_databases, get_providers
from autodeploy.shared.core.application.exceptions import UpstreamFailed
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.db.settings import SASettingsStore
from autodeploy.unit_of_work import SAUnitOfWork
from tests.helpers import drain, make_app

HOSTS = {
    "@postgres:5432": "@127.0.0.1:55432",
    "@redis:6379": "@127.0.0.1:56379",
    "@rabbitmq:5672": "@127.0.0.1:55672",
}


def inside(container: str, *command: str) -> str:
    result = subprocess.run(["docker", "exec", container, *command], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr + result.stdout
    return result.stdout


def reachable(url: str) -> str:
    """The URL applications get, from the point of view of this process."""
    for inside, outside in HOSTS.items():
        url = url.replace(inside, outside)
    return url


@pytest.fixture(params=list(get_providers()))
async def pair(request: pytest.FixtureRequest) -> AsyncIterator[tuple[str, list[dict[str, str]], list[str]]]:
    """Two resources of one kind and the variables their applications would get."""
    provider = get_providers()[request.param]
    names = [f"r_{uuid4().hex[-12:]}" for _ in range(2)]
    for name in names:
        await provider.provision(name, "first")
        await provider.provision(name, "secret")  # again: idempotent, and changes the password
    yield (
        request.param,
        [provider.variables(provider.variable, provider.schemes[0], name, "secret") for name in names],
        names,
    )
    for name in names:
        await provider.remove(name)
        await provider.remove(name)


async def test_resources_are_isolated(pair: tuple[str, list[dict[str, str]], list[str]]) -> None:
    kind, (mine, _), (my_name, other_name) = pair
    if kind == "postgres":
        url = reachable(mine["DATABASE_URL"])
        connection = await asyncpg.connect(url)
        await connection.execute("CREATE TABLE t (id int)")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await connection.execute("CREATE ROLE evil")
        await connection.close()
        for database in (other_name, "postgres"):
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await asyncpg.connect(url.rsplit("/", 1)[0] + "/" + database)
        with pytest.raises(asyncpg.InvalidPasswordError):
            await asyncpg.connect(url.replace(":secret@", ":first@"))
    elif kind == "redis":
        async with Redis.from_url(reachable(mine["REDIS_URL"])) as client:
            assert mine["REDIS_KEY_PREFIX"] == f"{my_name}:"
            await client.set(f"{my_name}:a", "1")
            for pattern in ("/0.celery.pidbox", "/0.celeryev/worker.*"):  # what a Celery worker needs
                async with client.pubsub() as channel:
                    await channel.psubscribe(f"{my_name}:{pattern}")
                    assert (await channel.get_message(timeout=2) or {})["type"] == "psubscribe"
            for command in (
                ("GET", f"{other_name}:a"),
                ("PSUBSCRIBE", f"{other_name}:/0.celery.pidbox"),
                ("PSUBSCRIBE", "*"),
                ("PUBLISH", f"{other_name}:/0.celery.pidbox", "shutdown"),
                ("FLUSHALL",),
                ("ACL", "LIST"),
                ("CONFIG", "GET", "*"),
            ):
                with pytest.raises(NoPermissionError):
                    await client.execute_command(*command)
    elif kind == "mysql":
        url = "mysql://{0}:secret@mysql:3306/{0}"
        assert mine == {"DATABASE_URL": url.format(my_name)}

        def mysql(statement: str, password: str = "secret") -> str:
            login = ("mysql", "-h127.0.0.1", f"-u{my_name}", f"-p{password}", "-N", "-e", statement)
            return inside("ad-test-mysql", *login)

        mysql(f"CREATE TABLE {my_name}.t (id int)")
        assert mysql("SHOW DATABASES").split() == ["information_schema", "performance_schema", my_name]
        for statement in (
            f"CREATE TABLE {other_name}.t (id int)",
            "CREATE USER evil",
            "SHOW GRANTS FOR root",
        ):
            with pytest.raises(AssertionError, match="denied"):
                mysql(statement)
        with pytest.raises(AssertionError, match="denied"):
            mysql("SELECT 1", password="first")
        with pytest.raises(AssertionError, match="denied"):  # the administrator over the network
            inside("ad-test-mysql", "mysql", "-h127.0.0.1", "-uroot", "-ptest", "-e", "SELECT 1")
    elif kind == "mongodb":

        def mongo(script: str, password: str = "secret") -> str:
            url = mine["MONGODB_URL"].replace("@mongodb:", "@127.0.0.1:").replace(":secret@", f":{password}@")
            return inside("ad-test-mongodb", "mongosh", "--quiet", url, "--eval", script)

        mongo("db.t.insertOne({a: 1}); db.t.createIndex({a: 1})")
        for script in (
            f"db.getSiblingDB('{other_name}').t.insertOne({{a: 1}})",
            "db.adminCommand({listDatabases: 1, authorizedDatabases: false})",
            "db.createUser({user: 'evil', pwd: 'evil', roles: []})",
        ):
            with pytest.raises(AssertionError, match=r"not authorized|Insufficient permissions"):
                mongo(script)
        with pytest.raises(AssertionError, match="Authentication failed"):
            mongo("1", password="first")
    else:
        async with httpx.AsyncClient(base_url="http://127.0.0.1:55673/api", auth=("admin", "test")) as http:
            permissions = (await http.get(f"/users/{my_name}/permissions")).json()
            assert [p["vhost"] for p in permissions] == [my_name]
            assert (await http.get(f"/users/{my_name}")).json()["tags"] == []


@pytest.mark.parametrize("kind", [ResourceKind.MYSQL, ResourceKind.MONGODB])
async def test_databases_are_dumped_and_restored(kind: ResourceKind, tmp_path: Path) -> None:
    database, name = get_databases()[kind], f"r_{uuid4().hex[-12:]}"
    await database.provision(name, "secret")

    def ask(statement: str) -> str:
        if kind is ResourceKind.MYSQL:
            login = ("mysql", "-h127.0.0.1", f"-u{name}", "-psecret", "-N", name, "-e", statement)
        else:
            url = f"mongodb://{name}:secret@127.0.0.1/{name}"
            login = ("mongosh", "--quiet", url, "--eval", statement)
        return inside(database.container, *login).strip()

    if kind is ResourceKind.MYSQL:
        fill = (
            "CREATE TABLE a (t varchar(9)); INSERT INTO a VALUES ('żółć'); CREATE VIEW v AS SELECT * FROM a;"
            "CREATE TRIGGER b BEFORE INSERT ON a FOR EACH ROW SET NEW.t = 'new'"
        )
        change, read = "DELETE FROM a; CREATE TABLE later (id int)", "SHOW TABLES; SELECT * FROM v"
    else:
        fill = "db.a.insertOne({t: 'żółć'}); db.a.createIndex({t: 1}, {name: 'own'})"
        change = "db.a.drop(); db.later.insertOne({})"
        read = "print(db.getCollectionNames(), db.a.findOne().t, db.a.getIndexes().map(i => i.name))"
    try:
        ask(fill)
        before = ask(read)
        assert "żółć" in before
        assert (await database.usage(name))["bytes"] > 0
        file = tmp_path / "dump"
        await database.dump(name, file)
        ask(change)
        old = tmp_path / "old"
        await database.restore(name, file, old)
        await database.provision(name, "secret")
        assert ask(read) == before
        # A file that does not load leaves the data alone.
        file.write_bytes(gzip.compress(b"nonsense"))
        with pytest.raises(UpstreamFailed):
            await database.restore(name, file, old)
        assert ask(read) == before and not old.exists()
    finally:
        await database.remove(name)
        await database.remove(f"{name}_new")


async def variables(app: dict[str, Any]) -> dict[str, str]:
    async with SAUnitOfWork() as uow:
        return await linked_variables(uow, get_providers(), get_cipher(), ApplicationID(UUID(app["id"])))


async def installed() -> None:
    async with session_scope() as session:
        services = {kind: ServiceStatus(installed=True, healthy=True) for kind in get_providers()}
        await SASettingsStore(session).put(ServicesStatus(services=services))


async def create(client: httpx.AsyncClient, app: dict[str, Any], kind: str) -> str:
    url = f"/api/v1/environments/{app['environment']['id']}/resources"
    response = await client.post(url, json={"name": kind, "kind": kind})
    assert response.status_code == 202, response.text
    result: str = response.json()["id"]
    return result


async def test_missing_service_is_refused(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    url = f"/api/v1/environments/{app['environment']['id']}/resources"
    assert (await client.post(url, json={"name": "db", "kind": "postgres"})).status_code == 409


async def test_link_rotate_and_delete(client: httpx.AsyncClient) -> None:
    await installed()
    app = await make_app(client)
    resource = await create(client, app, "postgres")
    links = f"/api/v1/applications/{app['id']}/links"
    link = await client.post(links, json={"resource_id": resource, "scheme": "postgresql+asyncpg"})
    assert link.json()["variables"] == ["DATABASE_URL"]
    assert (await client.post(links, json={"resource_id": resource})).status_code == 409  # variable taken
    assert (await client.post(links, json={"resource_id": resource, "scheme": "file"})).status_code == 400

    await drain()
    before = await variables(app)
    assert before["DATABASE_URL"].startswith("postgresql+asyncpg://r_")

    await client.post(f"/api/v1/resources/{resource}/rotate")
    await drain()
    after = await variables(app)
    assert after != before
    await (await asyncpg.connect(reachable(after["DATABASE_URL"]).replace("+asyncpg", ""))).close()

    environment = f"/api/v1/environments/{app['environment']['id']}"
    refused = await client.delete(f"/api/v1/resources/{resource}")
    assert (refused.status_code, "web" in refused.text) == (409, True)
    await client.delete(f"/api/v1/links/{link.json()['id']}")
    assert (await client.delete(f"/api/v1/resources/{resource}")).status_code == 202
    await drain()
    assert (await client.get("/api/v1/resources")).json() == []
    with pytest.raises(asyncpg.InvalidPasswordError):
        await asyncpg.connect(reachable(after["DATABASE_URL"]).replace("+asyncpg", ""))
    assert (await client.delete(environment)).status_code == 409  # the application is still there


async def test_resources_cannot_cross_environments(client: httpx.AsyncClient) -> None:
    await installed()
    app, other = await make_app(client), await make_app(client)
    resource = await create(client, other, "redis")
    response = await client.post(f"/api/v1/applications/{app['id']}/links", json={"resource_id": resource})
    assert response.status_code == 400
    await client.delete(f"/api/v1/resources/{resource}")
    await drain()
