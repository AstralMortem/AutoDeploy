"""Filling a database with the content of one on another server."""

from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from autodeploy.operations.core.application.commands import CopyDatabaseCommand, RequestCopyCommand
from autodeploy.operations.core.application.handlers.backups import ALERT, paused
from autodeploy.operations.core.application.ports import IOperationsUnitOfWork
from autodeploy.operations.core.application.services import emit
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.resources.core.application.exceptions import ResourceNotFound
from autodeploy.resources.core.application.ports import Databases
from autodeploy.resources.core.domain.entities import Resource
from autodeploy.resources.core.domain.enums import ResourceStatus
from autodeploy.resources.core.domain.exceptions import ResourceBusy
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.resources.core.domain.source import source_url
from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.shared.core.application.handlers import CommandHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


async def _ready(uow: IOperationsUnitOfWork, id: ResourceID) -> Resource:
    resource = await uow.resources.get(id)
    if resource is None:
        raise ResourceNotFound("Resource not found")
    if resource.status is not ResourceStatus.READY:
        raise ResourceBusy(f"The resource is {resource.status}")
    return resource


class RequestCopyCommandHandler(CommandHandler[RequestCopyCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: RequestCopyCommand) -> None:
        async with self._uow:
            resource = await _ready(self._uow, cmd.resource_id)
            url = source_url(resource.kind, cmd.url)
            payload = {"resource_id": str(resource.id), "url": self._cipher.encrypt(url)}
            await self._uow.jobs.enqueue("database.copy", payload, key=ALERT)  # not during a backup
            await self._uow.commit()


class CopyDatabaseCommandHandler(CommandHandler[CopyDatabaseCommand, None]):
    """Worker only."""

    def __init__(
        self,
        uow: IOperationsUnitOfWork,
        engine: IContainerEngine,
        databases: Databases,
        cipher: ICipher,
        home: Path,
    ) -> None:
        self._uow = uow
        self._engine = engine
        self._databases = databases
        self._cipher = cipher
        self._home = home

    async def handle(self, cmd: CopyDatabaseCommand) -> None:
        async with self._uow:
            resource = await _ready(self._uow, cmd.resource_id)
        link = f"/projects/{resource.environment.project.id}"
        try:
            await self._copy(resource, cmd.url)
        except Exception as error:
            message = str(error)
            for secret in (cmd.url, urlsplit(cmd.url).password, unquote(urlsplit(cmd.url).password or "")):
                message = message.replace(secret, "***") if secret else message
            title = f"Copying into {resource.name} failed. Its data is as before"
            await self._emit(EventLevel.ERROR, title, message, link)
            return
        await self._emit(EventLevel.INFO, f"Data copied into {resource.name}", "", link)

    async def _copy(self, resource: Resource, url: str) -> None:
        database, name = self._databases[resource.kind], resource.identifier
        # Not in /tmp: a dump can be larger than the memory.
        with TemporaryDirectory(prefix="copy-", dir=self._home) as directory:
            file = Path(directory) / "dump"
            await database.fetch(url, file)
            async with self._uow:  # it may have changed, for that can take long
                resource = await _ready(self._uow, resource.id)
            password = self._cipher.decrypt(resource.password)
            async with paused(self._engine, {user.id for user in resource.users}):
                await database.load(name, password, file)
                await database.provision(name, password)  # access rights of the new database

    async def _emit(self, level: EventLevel, title: str, message: str, link: str) -> None:
        async with self._uow:
            await emit(self._uow, level, title, message, link)
            await self._uow.commit()
