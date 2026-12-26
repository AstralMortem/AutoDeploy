"""Backups of everything that cannot be rebuilt: databases, volumes and platform.env.

A backup is a directory with a manifest. It appears under its final name only after every file in it
was read back successfully. Restoring a whole server is the job of scripts/restore.sh.
"""

import asyncio
import hashlib
import shutil
from pathlib import Path
from typing import IO

from pydantic import TypeAdapter
from sqlalchemy import make_url

from autodeploy.operations.core.application.exceptions import BackupFailed
from autodeploy.operations.core.application.ports import BackupContents, IBackupStore
from autodeploy.operations.core.domain.settings import Backup, BackupItem
from autodeploy.shared.core.domain import clock

PLATFORM_DB = "ad-platform-db"
HELPER_IMAGE = "postgres:18-alpine"  # present on every installation; only its tar is used
_lock = asyncio.Lock()
_manifest = TypeAdapter(Backup)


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
        raise BackupFailed(f"{command[0]} failed: {errors.decode(errors='replace')[-500:]}")


def _volume_command(volume: str, script: str, mode: str = "ro") -> tuple[str, ...]:
    options = ("--rm", "-i", "--network", "none", "--volume", f"{volume}:/data:{mode}", "--entrypoint", "sh")
    return ("docker", "run", *options, HELPER_IMAGE, "-c", script)


def _checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _describe(work: Path, labels: dict[str, str]) -> list[BackupItem]:
    return [
        BackupItem(path=path, label=label, size=(work / path).stat().st_size, sha256=_checksum(work / path))
        for path, label in labels.items()
    ]


async def _dump(container: str, user: str, database: str, target: Path) -> None:
    with target.open("wb") as file:
        await _run(
            "docker", "exec", container, "pg_dump", "-U", user, "-Fc", "--create", database, stdout=file
        )
    with target.open("rb") as file:  # read all of it back, without a database
        await _run("docker", "exec", "-i", container, "sh", "-c", "pg_restore -f /dev/null", stdin=file)


class DiskBackupStore(IBackupStore):
    def __init__(self, home: Path, database_url: str, postgres: str) -> None:
        self._home = home
        self._root = home / "backups"
        self._database_url = make_url(database_url)
        self._postgres = postgres  # container of the shared PostgreSQL

    async def create(self, contents: BackupContents) -> Backup:
        async with _lock:
            self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
            for leftover in self._root.glob("*.partial"):
                shutil.rmtree(leftover)
            now = clock.now()
            name = now.strftime("%Y%m%d-%H%M%S")
            work = self._root / f"{name}.partial"
            work.mkdir(mode=0o700)
            try:
                labels = await self._collect(work, contents)
                items = await asyncio.to_thread(_describe, work, labels)
                backup = Backup(name=name, created_at=now, items=items)
                (work / "manifest.json").write_bytes(_manifest.dump_json(backup, indent=2))
                sums = [f"{item.sha256}  {item.path}\n" for item in backup.items]
                (work / "SHA256SUMS").write_text("".join(sums))
            except BaseException:
                shutil.rmtree(work, ignore_errors=True)
                raise
            work.rename(self._root / name)
            return backup

    async def _collect(self, work: Path, contents: BackupContents) -> dict[str, str]:
        """Write every file; returns path -> description."""
        labels = {"platform.dump": "Platform settings, projects and history"}
        url = self._database_url
        await _dump(PLATFORM_DB, str(url.username), str(url.database), work / "platform.dump")
        environment = self._home / "platform.env"
        if environment.exists():
            shutil.copyfile(environment, work / "platform.env")
            (work / "platform.env").chmod(0o600)
            labels["platform.env"] = "Server configuration and encryption key"
        if contents.databases:
            command = ("docker", "exec", self._postgres, "pg_dumpall", "-U", "postgres", "--globals-only")
            with (work / "roles.sql").open("wb") as file:
                await _run(*command, stdout=file)
            labels["roles.sql"] = "Database users"
            (work / "databases").mkdir()
        for database, label in contents.databases.items():
            path = f"databases/{database}.dump"
            await _dump(self._postgres, "postgres", database, work / path)
            labels[path] = label
        if contents.volumes:
            (work / "volumes").mkdir()
        for volume, label in contents.volumes.items():
            path = f"volumes/{volume}.tar.gz"
            # shortcut: copied while the application runs, so files that change right now may be torn.
            # Stop the application around the copy if one stores a database in a volume.
            with (work / path).open("wb") as file:
                await _run(*_volume_command(volume, "tar czf - -C /data ."), stdout=file)
            with (work / path).open("rb") as file:
                await _run(*_volume_command(volume, "tar tzf - >/dev/null"), stdin=file)
            labels[path] = label
        return labels

    async def list_all(self) -> list[Backup]:
        return await asyncio.to_thread(self._read_manifests)

    def _read_manifests(self) -> list[Backup]:
        found = sorted(self._root.glob("*/manifest.json"), reverse=True)
        return [_manifest.validate_json(path.read_text()) for path in found]

    async def remove(self, backup: Backup) -> None:
        shutil.rmtree(self._root / backup.name)

    async def is_intact(self, backup: Backup, item: BackupItem) -> bool:
        return await asyncio.to_thread(_checksum, self._root / backup.name / item.path) == item.sha256

    async def restore_database(self, backup: Backup, item: BackupItem, database: str) -> None:
        new = f"{database}_new"
        await self._sql(
            f"DROP DATABASE IF EXISTS {new} WITH (FORCE)", f"CREATE DATABASE {new} OWNER {database}"
        )
        command = ("pg_restore", "-U", "postgres", "--exit-on-error", "--single-transaction", "-d", new)
        with (self._root / backup.name / item.path).open("rb") as stream:
            await _run("docker", "exec", "-i", self._postgres, *command, stdin=stream)
        await self._sql(
            f"DROP DATABASE IF EXISTS {database} WITH (FORCE)", f"ALTER DATABASE {new} RENAME TO {database}"
        )

    async def _sql(self, *statements: str) -> None:
        options = [part for statement in statements for part in ("-c", statement)]
        command = ("psql", "-qU", "postgres", "-v", "ON_ERROR_STOP=1", *options)
        await _run("docker", "exec", self._postgres, *command)

    async def restore_volume(self, backup: Backup, item: BackupItem, volume: str) -> None:
        file = self._root / backup.name / item.path
        with file.open("rb") as stream:
            await _run(*_volume_command(volume, "tar tzf - >/dev/null"), stdin=stream)
        script = "find /data -mindepth 1 -delete && tar xzf - -C /data"
        with file.open("rb") as stream:
            await _run(*_volume_command(volume, script, "rw"), stdin=stream)
