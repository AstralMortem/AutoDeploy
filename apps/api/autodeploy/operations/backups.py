"""Backups of everything that cannot be rebuilt: databases, volumes and platform.env. Worker only.

A backup is a directory with a manifest. It appears under its final name only after every file in it
was read back successfully. Restoring a whole server is the job of scripts/restore.sh.
"""

import asyncio
import hashlib
import shutil
from datetime import datetime
from pathlib import Path
from typing import IO, Any
from uuid import UUID

import structlog
from pydantic import BaseModel, Field
from sqlalchemy import make_url, select

from autodeploy.core.config import get_config
from autodeploy.core.crypto import decrypt
from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.errors import AppError
from autodeploy.core.jobs import Job, JobContext, enqueue, job, periodic
from autodeploy.identity.settings import load, save
from autodeploy.infrastructure.containers import APP_LABEL
from autodeploy.infrastructure.docker import get_docker
from autodeploy.operations.events import emit, set_alert
from autodeploy.projects.models import Application
from autodeploy.resources.models import Resource
from autodeploy.resources.providers import PROVIDERS

log = structlog.get_logger("autodeploy.backups")

PLATFORM_DB = "ad-platform-db"
HELPER_IMAGE = "postgres:18-alpine"  # present on every installation; only its tar is used
_lock = asyncio.Lock()


class BackupSettings(BaseModel):
    """Stored in settings under "backup_settings"."""

    hour: int | None = Field(default=3, ge=0, le=23)  # UTC; None: no schedule
    keep: int = Field(default=7, ge=1, le=365)


class BackupItem(BaseModel):
    path: str
    label: str
    size: int
    sha256: str


class Backup(BaseModel):
    name: str
    created_at: datetime
    items: list[BackupItem]


class BackupList(BaseModel):
    """What is on disk, reported for the API, which cannot see it. Settings key "backups"."""

    items: list[Backup] = []


def _directory() -> Path:
    return get_config().home_dir / "backups"


async def _run(*command: str, stdin: IO[bytes] | None = None, stdout: IO[bytes] | None = None) -> None:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=stdin or asyncio.subprocess.DEVNULL,
        stdout=stdout or asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, errors = await process.communicate()
    except asyncio.CancelledError:
        process.kill()
        raise
    if process.returncode:
        raise AppError(f"{command[0]} failed: {errors.decode(errors='replace')[-500:]}")


def _volume_command(volume: str, script: str, mode: str = "ro") -> tuple[str, ...]:
    options = ("--rm", "-i", "--network", "none", "--volume", f"{volume}:/data:{mode}", "--entrypoint", "sh")
    return ("docker", "run", *options, HELPER_IMAGE, "-c", script)


def _checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


async def create_backup() -> Backup:
    async with _lock:
        root = _directory()
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for leftover in root.glob("*.partial"):
            shutil.rmtree(leftover)
        now = utcnow()
        name = now.strftime("%Y%m%d-%H%M%S")
        work = root / f"{name}.partial"
        work.mkdir(mode=0o700)
        try:
            labels = await _collect(work)
            backup = Backup(name=name, created_at=now, items=await asyncio.to_thread(_describe, work, labels))
            (work / "manifest.json").write_text(backup.model_dump_json(indent=2))
            sums = [f"{item.sha256}  {item.path}\n" for item in backup.items]
            (work / "SHA256SUMS").write_text("".join(sums))
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        work.rename(root / name)
        return backup


def _describe(work: Path, labels: dict[str, str]) -> list[BackupItem]:
    return [
        BackupItem(path=path, label=label, size=(work / path).stat().st_size, sha256=_checksum(work / path))
        for path, label in labels.items()
    ]


async def _collect(work: Path) -> dict[str, str]:
    """Write every file; returns path -> description."""
    async with session_scope() as session:
        resources = (
            await session.scalars(
                select(Resource).where(Resource.kind == "postgres", Resource.status == "ready")
            )
        ).all()
        applications = (await session.scalars(select(Application).where(~Application.deleting))).all()
    labels = {"platform.dump": "Platform settings, projects and history"}
    url = make_url(get_config().database_url)
    await _dump(PLATFORM_DB, str(url.username), str(url.database), work / "platform.dump")
    environment = get_config().home_dir / "platform.env"
    if environment.exists():
        shutil.copyfile(environment, work / "platform.env")
        (work / "platform.env").chmod(0o600)
        labels["platform.env"] = "Server configuration and encryption key"
    if resources:
        container = PROVIDERS["postgres"].container
        with (work / "roles.sql").open("wb") as file:
            await _run(
                "docker", "exec", container, "pg_dumpall", "-U", "postgres", "--globals-only", stdout=file
            )
        labels["roles.sql"] = "Database users"
        (work / "databases").mkdir()
        for resource in resources:
            path = f"databases/{resource.identifier}.dump"
            await _dump(container, "postgres", resource.identifier, work / path)
            place = resource.environment
            labels[path] = f"Database {resource.name} ({place.project.name} / {place.name})"
    existing = await get_docker().volumes()
    for application in applications:
        for item in application.volumes:
            volume = application.volume_name(item["name"])
            if volume not in existing:  # never deployed
                continue
            (work / "volumes").mkdir(exist_ok=True)
            path = f"volumes/{volume}.tar.gz"
            # shortcut: copied while the application runs, so files that change right now may be torn.
            # Stop the application around the copy if one stores a database in a volume.
            with (work / path).open("wb") as file:
                await _run(*_volume_command(volume, "tar czf - -C /data ."), stdout=file)
            with (work / path).open("rb") as file:
                await _run(*_volume_command(volume, "tar tzf - >/dev/null"), stdin=file)
            place = application.environment
            labels[path] = (
                f"Volume {item['name']} of {application.name} ({place.project.name} / {place.name})"
            )
    return labels


async def _dump(container: str, user: str, database: str, target: Path) -> None:
    with target.open("wb") as file:
        await _run(
            "docker", "exec", container, "pg_dump", "-U", user, "-Fc", "--create", database, stdout=file
        )
    with target.open("rb") as file:  # read all of it back, without a database
        await _run("docker", "exec", "-i", container, "sh", "-c", "pg_restore -f /dev/null", stdin=file)


def list_backups() -> list[Backup]:
    found = _directory().glob("*/manifest.json")
    return [Backup.model_validate_json(path.read_text()) for path in sorted(found, reverse=True)]


async def _publish() -> None:
    items = await asyncio.to_thread(list_backups)
    async with session_scope() as session:
        await save(session, "backups", BackupList(items=items))


@job("backup.run")
async def run(ctx: JobContext) -> dict[str, Any]:
    try:
        backup = await create_backup()
    except Exception as error:
        async with session_scope() as session:
            await set_alert(session, "backup", str(error), "Backup failed", "/settings")
        raise
    async with session_scope() as session:
        settings = await load(session, "backup_settings", BackupSettings) or BackupSettings()
        await set_alert(session, "backup", None, "Backup failed", "/settings")
    # Only after a success, so failing backups never push out the good ones.
    for old in list_backups()[settings.keep :]:
        shutil.rmtree(_directory() / old.name)
    await _publish()
    return {"name": backup.name}


@job("backup.restore")
async def restore(ctx: JobContext) -> None:
    """Put one database or volume back. The applications using it are stopped meanwhile."""
    name, path = ctx.payload["name"], ctx.payload["path"]
    backup = next((item for item in list_backups() if item.name == name), None)
    item = next((item for item in backup.items if item.path == path), None) if backup else None
    if item is None:
        raise AppError("This backup no longer exists")
    file = _directory() / name / path
    try:
        if await asyncio.to_thread(_checksum, file) != item.sha256:
            raise AppError(f"{path} is damaged: its checksum does not match")
        async with session_scope() as session:
            applications = (await session.scalars(select(Application))).all()
            resources = (await session.scalars(select(Resource).where(Resource.kind == "postgres"))).all()
        if path.startswith("databases/"):
            resource = next((row for row in resources if row.identifier == file.stem), None)
            if resource is None:
                raise AppError("The database resource does not exist any more")
            await _paused({link.application_id for link in resource.links}, _restore_database(resource, file))
        else:
            volume = file.name.removesuffix(".tar.gz")
            owner = next(
                (a for a in applications if volume in {a.volume_name(v["name"]) for v in a.volumes}), None
            )
            if owner is None:
                raise AppError("The application's volume does not exist any more")
            await _paused({owner.id}, _restore_volume(volume, file))
    except Exception as error:
        async with session_scope() as session:
            await emit(session, "error", f"Restore failed: {item.label}", str(error), "/settings")
        raise
    async with session_scope() as session:
        await emit(session, "info", f"Restored: {item.label}", f"From the backup {name}", "/settings")


async def _paused(application_ids: set[UUID], work: Any) -> None:
    docker = get_docker()
    running = [
        container["Id"]
        for application_id in application_ids
        for container in await docker.containers(f"{APP_LABEL}={application_id}")
        if container["State"] == "running"
    ]
    try:
        for container in running:
            await docker.stop(container)
        await work
    finally:
        work.close()
        for container in running:
            await docker.start(container)


async def _restore_database(resource: Resource, file: Path) -> None:
    """Into a new database that replaces the old one only when it is complete."""
    provider = PROVIDERS["postgres"]
    name, new = resource.identifier, f"{resource.identifier}_new"

    async def sql(*statements: str) -> None:
        options = [part for statement in statements for part in ("-c", statement)]
        await _run(
            "docker", "exec", provider.container, "psql", "-qU", "postgres", "-v", "ON_ERROR_STOP=1", *options
        )

    await sql(f"DROP DATABASE IF EXISTS {new} WITH (FORCE)", f"CREATE DATABASE {new} OWNER {name}")
    command = ("pg_restore", "-U", "postgres", "--exit-on-error", "--single-transaction", "-d", new)
    with file.open("rb") as stream:
        await _run("docker", "exec", "-i", provider.container, *command, stdin=stream)
    await sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)", f"ALTER DATABASE {new} RENAME TO {name}")
    await provider.provision(name, decrypt(resource.password))  # access rights of the new database


async def _restore_volume(volume: str, file: Path) -> None:
    with file.open("rb") as stream:
        await _run(*_volume_command(volume, "tar tzf - >/dev/null"), stdin=stream)
    script = "find /data -mindepth 1 -delete && tar xzf - -C /data"
    with file.open("rb") as stream:
        await _run(*_volume_command(volume, script, "rw"), stdin=stream)


@periodic(300)
async def schedule() -> None:
    await _publish()
    now = utcnow()
    async with session_scope() as session:
        settings = await load(session, "backup_settings", BackupSettings) or BackupSettings()
        if settings.hour is None or now.hour != settings.hour:
            return
        today = now.replace(minute=0, second=0, microsecond=0)
        started = select(Job.id).where(Job.kind == "backup.run", Job.created_at >= today).limit(1)
        if await session.scalar(started) is None:
            await enqueue(session, "backup.run", key="backup", max_attempts=2)
