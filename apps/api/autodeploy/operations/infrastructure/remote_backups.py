"""Copies of the backups in an S3 bucket. Works with everything that speaks S3."""

import asyncio
import re
import shutil
from collections.abc import Callable
from functools import partial
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import certifi
import urllib3
from cryptography.fernet import InvalidToken
from minio import Minio
from minio.error import MinioException, S3Error
from pydantic import TypeAdapter, ValidationError

from autodeploy.operations.core.application.exceptions import RemoteRefused
from autodeploy.operations.core.application.ports import IRemoteBackups
from autodeploy.operations.core.domain.settings import Backup, RemoteBackupSettings
from autodeploy.operations.infrastructure.backups import checksum
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher

MARKER = "autodeploy-server"  # says whose folder it is
_NAME = re.compile(r"\d{8}-\d{6}")
_manifest = TypeAdapter(Backup)
_PART = 16 * 1024 * 1024


class S3Backups(IRemoteBackups):
    def __init__(self, settings: RemoteBackupSettings, cipher: ICipher, home: Path) -> None:
        self._bucket = settings.bucket
        self._folder = settings.folder
        self._cipher = cipher
        self._root = home / "backups"
        url = urlsplit(settings.endpoint)
        self._client = Minio(
            url.netloc,
            access_key=settings.access_key,
            secret_key=cipher.decrypt(settings.secret_key),
            secure=url.scheme == "https",
            region=settings.region,
            http_client=urllib3.PoolManager(
                timeout=urllib3.Timeout(connect=10, read=120),
                retries=urllib3.Retry(total=3, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504]),
                ca_certs=certifi.where(),
            ),
        )

    async def _call[T](self, work: Callable[[], T]) -> T:
        try:
            return await asyncio.to_thread(work)
        except S3Error as error:
            raise RemoteRefused(f"The storage refused: {error.message or error.code}") from error
        except (MinioException, urllib3.exceptions.HTTPError, ValueError) as error:
            raise RemoteRefused(f"The storage cannot be used: {str(error)[:300]}") from error

    def _read(self, path: str) -> bytes | None:
        try:
            response = self._client.get_object(self._bucket, f"{self._folder}/{path}")
        except S3Error as error:
            if error.code == "NoSuchKey":
                return None
            raise
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    async def check(self) -> None:
        marker = await self._call(lambda: self._read(MARKER))
        if marker is not None:
            try:
                self._cipher.decrypt(marker.decode())
            except (InvalidToken, ValueError) as error:
                raise RemoteRefused(
                    "This folder has the backups of another server. Choose another folder, or use the "
                    "SECRET_KEY of that server here"
                ) from error
        content = marker or self._cipher.encrypt("autodeploy").encode()
        await self._call(lambda: self._write(MARKER, content))

    def _write(self, path: str, content: bytes) -> None:
        self._client.put_object(self._bucket, f"{self._folder}/{path}", BytesIO(content), len(content))

    async def list_all(self) -> list[Backup]:
        return await self._call(self._list)

    def _names(self) -> list[str]:
        """Also of incomplete copies, newest first."""
        found = self._client.list_objects(self._bucket, prefix=f"{self._folder}/")
        names = [str(item.object_name).rstrip("/").rsplit("/", 1)[-1] for item in found if item.is_dir]
        return sorted((name for name in names if _NAME.fullmatch(name)), reverse=True)

    def _list(self) -> list[Backup]:
        result = []
        for name in self._names():
            if content := self._read(f"{name}/manifest.json"):
                try:
                    backup = _manifest.validate_json(content)
                except ValidationError:
                    continue
                if backup.name == name:
                    result.append(backup)
        return result

    async def upload(self, backup: Backup) -> None:
        # The manifest goes last: without it a copy does not count.
        for path in (*(item.path for item in backup.items), "SHA256SUMS", "manifest.json"):
            await self._call(partial(self._upload, backup.name, path))

    def _upload(self, name: str, path: str) -> None:
        file = str(self._root / name / path)
        self._client.fput_object(self._bucket, f"{self._folder}/{name}/{path}", file, part_size=_PART)

    async def prune(self, keep: int) -> None:
        await self._call(lambda: self._prune(keep))

    def _prune(self, keep: int) -> None:
        kept = [backup.name for backup in self._list()][:keep]
        for name in self._names():
            # An incomplete copy newer than the last good one may still be finished by the next attempt.
            if kept and name not in kept and name < kept[0]:
                # The manifest first, so what is half removed is not listed.
                self._client.remove_object(self._bucket, f"{self._folder}/{name}/manifest.json")
                prefix = f"{self._folder}/{name}/"
                for item in self._client.list_objects(self._bucket, prefix=prefix, recursive=True):
                    self._client.remove_object(self._bucket, str(item.object_name))

    async def fetch(self, backup: Backup) -> None:
        work = self._root / f"{backup.name}.partial"
        paths = [item.path for item in backup.items]
        for path in paths:  # the bucket decides these
            if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
                raise RemoteRefused(f"{path} is not a file of a backup")
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(mode=0o700)
        try:
            for path in (*paths, "SHA256SUMS", "manifest.json"):
                await self._call(partial(self._fetch, backup.name, path, work))
            for item in backup.items:
                if await asyncio.to_thread(checksum, work / item.path) != item.sha256:
                    raise RemoteRefused(f"{item.path} is damaged: its checksum does not match")
            if (work / "platform.env").exists():
                (work / "platform.env").chmod(0o600)
            work.rename(self._root / backup.name)
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise

    def _fetch(self, name: str, path: str, work: Path) -> None:
        # fget_object also creates the folders.
        self._client.fget_object(self._bucket, f"{self._folder}/{name}/{path}", str(work / path))


def open_remote(settings: RemoteBackupSettings) -> S3Backups:
    return S3Backups(settings, get_cipher(), get_config().home_dir)
