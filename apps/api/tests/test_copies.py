"""Copying databases from "another server": the test containers, by their address on the bridge network."""

import gzip
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, update

from autodeploy.resources.core.application.exceptions import OldContentKept
from autodeploy.resources.core.application.services import old_content
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.source import source_url
from autodeploy.resources.infrastructure import providers
from autodeploy.resources.infrastructure.orm import ResourceORM
from autodeploy.resources.infrastructure.providers import get_databases
from autodeploy.shared.core.application.exceptions import UpstreamFailed
from autodeploy.shared.core.domain.exceptions import ValidationError
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.jobs import JobORM, SAJobQueue
from tests.helpers import drain, make_app
from tests.test_resources import create, inside, installed

ADDRESS = "{{.NetworkSettings.Networks.bridge.IPAddress}}"


@pytest.mark.parametrize(
    ("kind", "url"),
    [
        ("postgres", "mysql://a:b@c/d"),
        ("postgres", "postgresql://a:b@c"),
        ("postgres", "postgresql:///d"),
        ("postgres", "postgresql://a:b@c:port/d"),
        ("postgres", "--help"),
        ("mongodb", "mongodb://a:b@c/"),
        ("redis", "redis://a:b@c/0"),
    ],
)
def test_bad_addresses(kind: str, url: str) -> None:
    with pytest.raises(ValidationError):
        source_url(ResourceKind(kind), url)


def test_addresses() -> None:
    assert source_url(ResourceKind.POSTGRES, " postgresql+asyncpg://a:b@c/d ") == "postgresql://a:b@c/d"
    several = "mongodb+srv://a:b@c,d/e?tls=true"
    assert source_url(ResourceKind.MONGODB, several) == several


def _postgres(name: str, statement: str) -> str:
    return inside("ad-test-db", "psql", "-qtA", "-U", "postgres", "-d", name, "-c", statement).strip()


def _mysql(name: str, statement: str) -> str:
    return inside("ad-test-mysql", "mysql", "-uroot", "-ptest", "-N", name, "-e", statement).strip()


def _mongo(name: str, statement: str) -> str:
    script = f"db = db.getSiblingDB('{name}'); {statement}"
    login = ("-u", "root", "-p", "test", "--eval", script)
    return inside("ad-test-mongodb", "mongosh", "--quiet", *login).strip()


CASES: dict[str, tuple[Callable[[str, str], str], str, str, str]] = {
    "postgres": (
        _postgres,
        "CREATE EXTENSION citext; SET ROLE {name}; CREATE TABLE a (t citext); INSERT INTO a VALUES ('żółć');"
        "CREATE VIEW v AS SELECT * FROM a",
        "SELECT t, tableowner FROM v, pg_tables WHERE tablename = 'a'",
        "żółć|{name}",
    ),
    "mysql": (
        _mysql,  # as root, who is not there on the new server
        "CREATE TABLE a (t varchar(40)); INSERT INTO a VALUES ('DEFINER=`a`@`b`ż'); "
        "CREATE VIEW v AS SELECT * FROM a; CREATE TRIGGER b BEFORE INSERT ON a FOR EACH ROW SET NEW.t = 'n'",
        "SELECT t, definer FROM v, information_schema.triggers WHERE trigger_schema = '{name}'",
        "DEFINER=`a`@`b`ż\t{name}@%",
    ),
    "mongodb": (_mongo, "db.a.insertOne({t: 'żółć'})", "print(db.a.findOne().t)", "żółć"),
}


@pytest.mark.docker
@pytest.mark.parametrize("kind", list(CASES))
async def test_copy(
    client: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    ask, fill, read, expected = CASES[kind]
    database = get_databases()[ResourceKind(kind)]
    monkeypatch.setattr(get_config(), "home_dir", tmp_path)
    if kind == "postgres":
        monkeypatch.setattr(database, "container", "ad-test-db", raising=False)
    await installed()
    app = await make_app(client)
    resource = await create(client, app, kind)
    await drain()
    name = f"r_{resource.replace('-', '')[-12:]}"
    command = ["docker", "inspect", "-f", ADDRESS, database.container]
    host = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()

    source = f"r_{uuid4().hex[-12:]}"
    await database.provision(source, "secret")
    path = f"/api/v1/resources/{resource}/copy"
    [url] = database.variables("X", database.schemes[0], source, "secret").values()
    url = url.replace(f"@{database.host}:", f"@{host}:")
    try:
        ask(source, fill.replace("{name}", source))
        assert (await client.post(path, json={"url": url})).status_code == 202
        await drain()
        newest = (await client.get("/api/v1/events")).json()[0]
        assert newest["title"] == f"Data copied into {kind}", newest["message"]
        assert ask(name, read.format(name=name)) == expected.format(name=name)

        # Nothing changes when it fails, and the password stays out of the message.
        await client.post(path, json={"url": url.replace(":secret@", ":wrong-one@")})
        await drain()
        newest = (await client.get("/api/v1/events")).json()[0]
        assert "failed" in newest["title"] and newest["message"] and "wrong-one" not in newest["message"]
        assert ask(name, read.format(name=name)) == expected.format(name=name)
        assert list(tmp_path.iterdir()) == []
        assert (await client.post(path, json={"url": "file:///etc/passwd"})).status_code == 400
    finally:
        await database.remove(source)
        await database.remove(name)


@pytest.mark.docker
@pytest.mark.parametrize("kind", [ResourceKind.MYSQL, ResourceKind.MONGODB])
async def test_old_content_survives_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: ResourceKind
) -> None:
    ask, fill, read, expected = CASES[kind]
    database: Any = get_databases()[kind]
    name = f"r_{uuid4().hex[-12:]}"
    await database.provision(name, "secret")
    original, broken = type(database)._fill, 1

    async def fill_or_fail(self: Any, target: str, *rest: Any) -> None:
        nonlocal broken
        if target == name and broken:  # after the trial, with the old content gone
            broken -= 1
            await original(self, target, *rest)
            raise UpstreamFailed("disk full")
        await original(self, target, *rest)

    try:
        dump = tmp_path / "dump"
        await database.dump(name, dump)  # empty
        ask(name, fill.replace("{name}", name))
        monkeypatch.setattr(type(database), "_fill", fill_or_fail)
        with pytest.raises(UpstreamFailed, match="disk full"), old_content(tmp_path, kind, name) as old:
            await database.load(name, "secret", dump, old)
        if kind is ResourceKind.MYSQL:
            assert ask(name, "SELECT t FROM v") == "DEFINER=`a`@`b`ż"
        else:
            assert ask(name, read) == expected
        assert list(tmp_path.iterdir()) == [dump]

        broken = 2  # putting it back fails too
        with pytest.raises(OldContentKept) as error, old_content(tmp_path, kind, name) as old:
            await database.load(name, "secret", dump, old)
        (kept,) = [file for file in tmp_path.iterdir() if file != dump]
        assert str(kept) in str(error.value)
        await database.restore(name, kept, tmp_path / "old")
        assert ask(name, "SELECT COUNT(*) FROM a" if kind is ResourceKind.MYSQL else read) in ("1", expected)
    finally:
        await database.remove(name)


@pytest.mark.docker
async def test_a_dump_cannot_run_commands(tmp_path: Path) -> None:
    """It comes from a server that anybody may control, and the root password is in the container."""
    database = get_databases()[ResourceKind.MYSQL]
    name, proof = f"r_{uuid4().hex[-12:]}", f"/tmp/{uuid4().hex}"
    await database.provision(name, "secret")
    source = tmp_path / "dump"
    try:
        for command in (f"\\! touch {proof}", f"system touch {proof}"):
            source.write_bytes(gzip.compress(f"SELECT 1;\n{command}\n;SELECT 1;\n".encode()))
            with pytest.raises(UpstreamFailed):
                await database.load(name, "secret", source, tmp_path / "old")
            inside("ad-test-mysql", "test", "!", "-e", proof)
    finally:
        await database.remove(name)


@pytest.mark.docker
async def test_a_silent_server_does_not_block(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "COPY_SECONDS", 5)  # enough to start the container
    with pytest.raises(UpstreamFailed, match="in time"):
        await providers._outside("alpine:3", "sleep 60", {"MARK": "x"}, tmp_path / "dump")
    left = ["docker", "ps", "-aq", "--filter", "name=ad-copy-"]
    assert subprocess.run(left, capture_output=True, text=True, check=True).stdout == ""


async def test_backups_do_not_wait_for_a_copy(client: httpx.AsyncClient) -> None:
    async with session_scope() as session:
        queue = SAJobQueue(session)
        await queue.enqueue("backup.run", key="backup")
    await installed()
    resource = await create(client, await make_app(client), "postgres")
    async with session_scope() as session:
        await session.execute(update(ResourceORM).values(status="ready"))
    body = {"url": "postgresql://a:b@c/d"}
    assert (await client.post(f"/api/v1/resources/{resource}/copy", json=body)).status_code == 202
    async with session_scope() as session:
        keys = dict((await session.execute(select(JobORM.kind, JobORM.key))).tuples().all())
    assert keys["database.copy"] != keys["backup.run"]
