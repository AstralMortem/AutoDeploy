"""Copying databases from "another server": the test containers, by their address on the bridge network."""

import subprocess
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.source import source_url
from autodeploy.resources.infrastructure.providers import get_databases
from autodeploy.shared.core.domain.exceptions import ValidationError
from autodeploy.shared.infrastructure.config import get_config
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
