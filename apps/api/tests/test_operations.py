import datetime as dt
import subprocess
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from minio import Minio
from sqlalchemy import select

from autodeploy.operations.cli import after_restore
from autodeploy.operations.core.application.exceptions import RemoteRefused
from autodeploy.operations.core.application.handlers import backups as backup_handlers
from autodeploy.operations.core.domain.settings import Backup, BackupItem, RemoteBackupSettings
from autodeploy.operations.infrastructure import backups
from autodeploy.operations.infrastructure.certificates import certificate_problem
from autodeploy.operations.infrastructure.orm import EventORM
from autodeploy.operations.infrastructure.remote_backups import open_remote
from autodeploy.operations.presentation import jobs as operations
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.projects.infrastructure.orm import ApplicationORM
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.resources.core.domain.settings import ServicesStatus, ServiceStatus
from autodeploy.resources.infrastructure.providers import get_providers
from autodeploy.runtime.infrastructure.server import HostMonitor
from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.db.settings import SASettingsStore
from autodeploy.shared.infrastructure.jobs import JobORM, SAJobQueue
from autodeploy.unit_of_work import SAUnitOfWork
from tests.conftest import SERVER
from tests.helpers import drain, make_app


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    (path / "platform.env").write_text("SECRET_KEY=the-key\n")
    monkeypatch.setattr(get_config(), "home_dir", path)
    monkeypatch.setattr(backups, "PLATFORM_DB", "ad-test-db")
    monkeypatch.setattr(get_providers()["postgres"], "container", "ad-test-db", raising=False)
    return path


def docker(*arguments: str) -> str:
    return subprocess.run(["docker", *arguments], check=True, capture_output=True, text=True).stdout


async def status(client: httpx.AsyncClient) -> dict[str, Any]:
    result: dict[str, Any] = (await client.get("/api/v1/backups")).json()
    return result


@pytest.mark.docker
async def test_backup_and_restore(client: httpx.AsyncClient, home: Path) -> None:
    async with session_scope() as session:
        kinds = {kind: ServiceStatus(installed=True, healthy=True) for kind in get_providers()}
        await SASettingsStore(session).put(ServicesStatus(services=kinds))
    volumes = [{"name": "files", "path": "/data"}]
    app = await make_app(client, volumes=volumes, strategy="recreate")
    environment = app["environment"]["id"]
    body = {"name": "main", "kind": "postgres"}
    created = (await client.post(f"/api/v1/environments/{environment}/resources", json=body)).json()
    await drain()
    async with SAUnitOfWork() as uow:
        resource = await uow.resources.get(ResourceID(UUID(created["id"])))
        application = await uow.applications.get(ApplicationID(UUID(app["id"])))
    assert resource and application
    database, volume = resource.identifier, application.volume_name("files")
    helper = ("run", "--rm", "-v", f"{volume}:/data", backups.HELPER_IMAGE)

    async def rows() -> list[int]:
        connection = await asyncpg.connect(f"{SERVER}/{database}")
        try:
            return [row["id"] for row in await connection.fetch("SELECT id FROM orders ORDER BY id")]
        finally:
            await connection.close()

    async def execute(statement: str) -> None:
        connection = await asyncpg.connect(f"{SERVER}/{database}")
        await connection.execute(statement)
        await connection.close()

    try:
        await execute(
            f"SET ROLE {database}; CREATE TABLE orders (id int); INSERT INTO orders VALUES (1), (2)"
        )
        docker(*helper, "sh", "-c", "echo original > /data/a; chown 1234 /data/a")
        assert (await client.post("/api/v1/backups")).status_code == 202
        await drain()
        (backup,) = (await status(client))["backups"]
        assert {item["path"].split("/")[0] for item in backup["items"]} == {
            "platform.dump", "platform.env", "roles.sql", "databases", "volumes"}  # fmt: skip
        directory = home / "backups" / backup["name"]
        assert directory.stat().st_mode & 0o777 == 0o700
        subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=directory, check=True, capture_output=True)

        await execute("DELETE FROM orders; CREATE TABLE later (id int)")
        docker(*helper, "sh", "-c", "echo changed > /data/a; touch /data/b")
        for item in backup["items"]:
            answer = await client.post(
                f"/api/v1/backups/{backup['name']}/restore", json={"path": item["path"]}
            )
            assert answer.status_code == (202 if "/" in item["path"] else 400)
        await drain()
        assert await rows() == [1, 2]
        listing = docker(*helper, "sh", "-c", "cat /data/a; stat -c %u /data/a; ls /data").split()
        assert listing == ["original", "1234", "a"]
        # The application's user still owns its tables, and others still cannot connect.
        connection = await asyncpg.connect(f"{SERVER}/{database}")
        owner = await connection.fetchval("SELECT tableowner FROM pg_tables WHERE tablename = 'orders'")
        public = await connection.fetchval(
            "SELECT count(*) FROM pg_database, aclexplode(datacl) a WHERE datname = $1 AND a.grantee = 0",
            database,
        )
        await connection.close()
        assert (owner, public) == (database, 0)

        # A damaged file is refused, and the data stays.
        dump = directory / "databases" / f"{database}.dump"
        dump.write_bytes(dump.read_bytes()[:-10] + b"0123456789")
        path = f"databases/{database}.dump"
        await client.post(f"/api/v1/backups/{backup['name']}/restore", json={"path": path})
        await drain()
        assert await rows() == [1, 2]
        events = (await client.get("/api/v1/events")).json()
        assert "checksum" in events[0]["message"]
    finally:
        docker("volume", "rm", volume)
        await get_providers()["postgres"].remove(database)


async def test_backup_failure_and_retention(
    client: httpx.AsyncClient, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await client.put("/api/v1/backups/settings", json={"hour": None, "keep": 2})
    results: list[str | Exception] = ["1", "2", "3", RuntimeError("no space left"), "4"]

    async def collect(self: backups.DiskBackupStore, work: Path, contents: object) -> dict[str, str]:
        result = results.pop(0)
        if isinstance(result, Exception):
            raise result
        (work / "platform.dump").write_text(result)
        return {"platform.dump": "Platform"}

    times = iter(clock.now() + dt.timedelta(minutes=n) for n in range(5))
    monkeypatch.setattr(backups.DiskBackupStore, "_collect", collect)
    monkeypatch.setattr(backups, "clock", SimpleNamespace(now=lambda: next(times)))

    async def attempt() -> list[str]:
        await client.post("/api/v1/backups")
        await drain()
        found = (await status(client))["backups"]
        return [(home / "backups" / b["name"] / "platform.dump").read_text() for b in found]

    await attempt()
    await attempt()
    assert await attempt() == ["3", "2"]
    assert await attempt() == ["3", "2"]  # failed: the good ones stay
    assert not list((home / "backups").glob("*.partial"))
    (alert,) = (await client.get("/api/v1/events", params={"open_only": True})).json()
    assert (alert["title"], alert["message"]) == ("Backup failed", "no space left")
    assert await attempt() == ["4", "3"]
    assert (await client.get("/api/v1/events", params={"open_only": True})).json() == []


async def test_schedule_runs_once_a_day(
    client: httpx.AsyncClient, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def count() -> int:
        async with session_scope() as session:
            return len((await session.scalars(select(JobORM.id).where(JobORM.kind == "backup.run"))).all())

    now = clock.now()
    await client.put("/api/v1/backups/settings", json={"hour": (now.hour + 1) % 24})
    await operations.schedule()
    assert await count() == 0
    await client.put("/api/v1/backups/settings", json={"hour": now.hour})
    monkeypatch.setattr(backup_handlers, "clock", SimpleNamespace(now=lambda: now))
    await operations.schedule()
    await operations.schedule()
    assert await count() == 1


async def test_alert_opens_once_and_resolves(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[dict[str, Any]] = []

    async def post(self: httpx.AsyncClient, url: str, **options: Any) -> httpx.Response:
        sent.append({"url": url, **options["json"]})
        return httpx.Response(200)

    hook = "https://hooks.example.com/secret-path"
    channel = {"name": "Chat", "kind": "webhook", "webhook_url": hook}
    assert (await client.post("/api/v1/settings/alerting/channels", json=channel)).status_code == 204
    assert "secret-path" not in (await client.get("/api/v1/settings/alerting")).text

    async def disk(used: int) -> None:
        status = replace(HostMonitor(get_config().traefik_dir).read(), disk_total=100, disk_used=used)
        async with session_scope() as session:
            await SASettingsStore(session).put(status)
        await operations.check_alerts()

    await disk(50)
    await disk(90)
    await disk(91)
    assert [e["title"] for e in (await client.get("/api/v1/events")).json()] == ["The disk is almost full"]
    await disk(60)
    assert (await client.get("/api/v1/events", params={"open_only": True})).json() == []
    with monkeypatch.context() as patch:
        patch.setattr(httpx.AsyncClient, "post", post)
        await drain()
    assert sorted(item["title"] for item in sent) == [
        "\u2705 Resolved: The disk is almost full",
        "\U0001f6a8 The disk is almost full",
    ]
    assert sent[0]["url"] == hook


async def test_crash_alert(client: httpx.AsyncClient) -> None:
    app = await make_app(client)

    async def runtime(value: str) -> list[str]:
        async with session_scope() as session:
            (await session.get_one(ApplicationORM, UUID(app["id"]))).runtime_status = value
        await operations.check_alerts()
        return [e["title"] for e in (await client.get("/api/v1/events?open_only=true")).json()]

    assert "is crashing" in (await runtime("crashing"))[0]
    assert await runtime("running") == []


async def test_audit_log(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    variables = [{"name": "TOKEN", "value": "do-not-log-me"}]
    await client.put(f"/api/v1/applications/{app['id']}/variables", json=variables)
    await client.delete(f"/api/v1/applications/{uuid4()}")
    response = await client.get("/api/v1/audit")
    entries = response.json()
    assert [(e["method"], e["status"]) for e in entries] == [
        ("DELETE", 404), ("PUT", 204), ("POST", 201), ("POST", 201)]  # fmt: skip
    assert {e["email"] for e in entries} == {"admin@example.com"}
    assert "do-not-log-me" not in response.text


def certificate(days: int, name: str) -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    now = clock.now()
    builder = x509.CertificateBuilder(
        subject, subject, key.public_key(), 1, now, now + dt.timedelta(days=days)
    )
    return builder.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)


def test_certificate_problems() -> None:
    assert certificate_problem(certificate(60, "shop.test")) is None
    assert "expires in" in (certificate_problem(certificate(5, "shop.test")) or "")
    assert "No certificate" in (certificate_problem(certificate(60, "TRAEFIK DEFAULT CERT")) or "")


async def test_after_restore_drops_open_work(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    deployment = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()
    async with session_scope() as session:
        await SAJobQueue(session).enqueue("backup.run")
    await after_restore()
    async with session_scope() as session:
        assert (await session.scalars(select(JobORM.id))).all() == []
        assert (await session.scalars(select(EventORM.id))).all() == []
    found = (await client.get(f"/api/v1/deployments/{deployment['id']}")).json()
    assert (found["status"], found["error"]) == ("failed", "Interrupted by a restore")


@pytest.fixture
def bucket() -> str:
    name = f"test-{uuid4().hex}"
    Minio("127.0.0.1:57070", "test", "test-secret", secure=False, region="us-east-1").make_bucket(name)
    return name


async def test_backups_are_copied_to_a_bucket(
    client: httpx.AsyncClient, home: Path, bucket: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def collect(self: backups.DiskBackupStore, work: Path, contents: object) -> dict[str, str]:
        (work / "databases").mkdir()
        (work / "databases" / "r_1.dump").write_text("dump")
        (work / "platform.env").write_text("SECRET_KEY=the-key")
        return {"databases/r_1.dump": "Database", "platform.env": "Settings"}

    times = iter(clock.now() + dt.timedelta(minutes=n) for n in range(9))
    monkeypatch.setattr(backups.DiskBackupStore, "_collect", collect)
    monkeypatch.setattr(backups, "clock", SimpleNamespace(now=lambda: next(times)))

    async def back_up() -> dict[str, Any]:
        await client.post("/api/v1/backups")
        await drain()
        return await status(client)

    await client.put("/api/v1/backups/settings", json={"hour": None, "keep": 1})
    await back_up()
    url = "/api/v1/backups/remote"
    remote = {"endpoint": "http://127.0.0.1:57070", "bucket": bucket, "folder": "a/b", "access_key": "test"}
    remote |= {"keep": 2}
    for wrong in ({"secret_key": "nope"}, {}, {"secret_key": "test-secret", "bucket": "missing-bucket"}):
        assert (await client.put(url, json={**remote, **wrong})).status_code == 502
    saved = await client.put(url, json={**remote, "secret_key": "test-secret"})
    assert saved.status_code == 204, saved.text
    await drain()
    found = await status(client)
    first = found["remote_backups"][0]
    assert [first] == found["backups"]  # what was there before connecting is copied too
    assert "test-secret" not in str(found) and found["remote"]["bucket"] == bucket

    await back_up()
    found = await back_up()
    assert (len(found["backups"]), len(found["remote_backups"])) == (1, 2)
    assert first not in found["remote_backups"]
    storage = Minio("127.0.0.1:57070", "test", "test-secret", secure=False, region="us-east-1")
    names = [str(item.object_name) for item in storage.list_objects(bucket, recursive=True)]
    assert len(names) == 1 + 2 * 4 and not any(first["name"] in name for name in names)

    # An older one comes back, complete and private.
    old = found["remote_backups"][1]["name"]
    assert (await client.post(f"{url}/20200101-000000/fetch")).status_code == 404
    assert (await client.post(f"{url}/{old}/fetch")).status_code == 202
    await drain()
    assert old in [item["name"] for item in (await status(client))["backups"]]
    directory = home / "backups" / old
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=directory, check=True, capture_output=True)
    assert (directory / "platform.env").stat().st_mode & 0o777 == 0o600

    # Without its manifest a copy does not count, and is made again.
    storage.remove_object(bucket, f"a/b/{old}/manifest.json")
    await client.put(url, json={**remote, "keep": 3})  # the same server: the key is kept
    await drain()
    assert old in [item["name"] for item in (await status(client))["remote_backups"]]

    # The key is not sent anywhere else, and nobody writes into the folder of another server.
    moved = {**remote, "endpoint": "http://127.0.0.1:1"}
    assert "secret key" in (await client.put(url, json=moved)).text
    other = Fernet(Fernet.generate_key()).encrypt(b"autodeploy")
    storage.put_object(bucket, "a/b/autodeploy-server", BytesIO(other), len(other))
    refused = await client.put(url, json=remote)
    assert refused.status_code == 502 and "another server" in refused.text
    await back_up()
    (alert,) = (await client.get("/api/v1/events", params={"open_only": True})).json()
    assert "bucket failed" in alert["title"]
    assert (await client.delete(url)).status_code == 204
    assert (await client.get("/api/v1/events", params={"open_only": True})).json() == []
    assert (await status(client))["remote"] is None


async def test_fetch_stays_inside_the_backup(bucket: str, home: Path) -> None:
    settings = RemoteBackupSettings(
        endpoint="http://127.0.0.1:57070", bucket=bucket, folder="x", region="us-east-1",
        access_key="test", secret_key=get_cipher().encrypt("test-secret"),
    )  # fmt: skip
    item = BackupItem(path="../../evil", label="", size=1, sha256="")
    with pytest.raises(RemoteRefused, match="not a file"):
        await open_remote(settings).fetch(Backup("20260101-000000", clock.now(), [item]))
