import asyncio
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from autodeploy.operations.core.application.commands import (
    CopyBackupsCommand,
    DisconnectRemoteBackupsCommand,
    FetchBackupCommand,
    RequestFetchBackupCommand,
    RequestRestoreCommand,
    RestoreBackupCommand,
    RunBackupCommand,
    SaveBackupSettingsCommand,
    SaveRemoteBackupsCommand,
    ScheduleBackupCommand,
    StartBackupCommand,
)
from autodeploy.operations.core.application.exceptions import (
    BackupNotFound,
    NotRestorable,
    RemoteRefused,
    RestoreFailed,
)
from autodeploy.operations.core.application.ports import (
    BackupContents,
    IBackupStore,
    IOperationsUnitOfWork,
    IRemoteBackups,
    OpenRemoteBackups,
)
from autodeploy.operations.core.application.queries import BackupStatusDTO, GetBackupStatusQuery
from autodeploy.operations.core.application.services import emit, set_alert
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.settings import (
    Backup,
    BackupItem,
    BackupList,
    BackupSettings,
    RemoteBackupList,
    RemoteBackupSettings,
)
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.runtime.core.application.pause import job_starts
from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain import clock

ALERT = "backup"  # also the key that keeps backup jobs from running at the same time
FAILED = "Backup failed"
LINK = "/settings"
REMOTE_ALERT = "backup-remote"
COPY_FAILED = "Copying backups to the bucket failed"
JOBS = ("backup.run", "backup.restore", "backup.copy", "backup.fetch")


class GetBackupStatusQueryHandler(QueryHandler[GetBackupStatusQuery, BackupStatusDTO]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetBackupStatusQuery) -> BackupStatusDTO:
        async with self._uow:
            return BackupStatusDTO(
                settings=await self._uow.settings.get(BackupSettings) or BackupSettings(),
                backups=(await self._uow.settings.get(BackupList) or BackupList()).items,
                remote=await self._uow.settings.get(RemoteBackupSettings),
                remote_backups=(await self._uow.settings.get(RemoteBackupList) or RemoteBackupList()).items,
                running=await self._uow.jobs.has_open(*JOBS),
            )


class SaveBackupSettingsCommandHandler(CommandHandler[SaveBackupSettingsCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SaveBackupSettingsCommand) -> None:
        async with self._uow:
            await self._uow.settings.put(cmd.settings)
            await self._uow.commit()


class StartBackupCommandHandler(CommandHandler[StartBackupCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: StartBackupCommand) -> None:
        async with self._uow:
            await self._uow.jobs.enqueue("backup.run", key=ALERT)
            await self._uow.commit()


class RequestRestoreCommandHandler(CommandHandler[RequestRestoreCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RequestRestoreCommand) -> None:
        async with self._uow:
            known = await self._uow.settings.get(BackupList) or BackupList()
            backup = known.find(cmd.name)
            item = backup.item(cmd.path) if backup else None
            if item is None:
                raise BackupNotFound("This backup does not exist")
            if not (item.is_database or item.is_volume):
                raise NotRestorable("The platform itself is restored with scripts/restore.sh")
            payload = {"name": cmd.name, "path": cmd.path}
            await self._uow.jobs.enqueue("backup.restore", payload, key=ALERT)
            await self._uow.commit()


async def _publish(uow: IOperationsUnitOfWork, store: IBackupStore) -> None:
    items = await store.list_all()
    async with uow:
        await uow.settings.put(BackupList(items=items))
        await uow.commit()


# No backup while a database or volume is being replaced. The key of the queue is not enough: copying from
# another server can take hours, and only its last step needs this.
content_lock = asyncio.Lock()


class RunBackupCommandHandler(CommandHandler[RunBackupCommand, str]):
    """Worker only. Returns the name of the backup."""

    def __init__(self, uow: IOperationsUnitOfWork, store: IBackupStore, engine: IContainerEngine) -> None:
        self._uow = uow
        self._store = store
        self._engine = engine

    async def handle(self, cmd: RunBackupCommand) -> str:
        try:
            async with content_lock:
                backup = await self._store.create(await self._contents())
        except Exception as error:
            async with self._uow:
                await set_alert(self._uow, ALERT, str(error), FAILED, LINK)
                await self._uow.commit()
            raise
        async with self._uow:
            settings = await self._uow.settings.get(BackupSettings) or BackupSettings()
            await set_alert(self._uow, ALERT, None, FAILED, LINK)
            await self._uow.commit()
        # Only after a success, so failing backups never push out the good ones.
        for old in (await self._store.list_all())[settings.keep :]:
            await self._store.remove(old)
        await _publish(self._uow, self._store)
        async with self._uow:
            if await self._uow.settings.get(RemoteBackupSettings):
                await self._uow.jobs.enqueue("backup.copy", key=ALERT, max_attempts=4)
                await self._uow.commit()
        return backup.name

    async def _contents(self) -> BackupContents:
        async with self._uow:
            resources = await self._uow.resources.list_ready()
            applications = await self._uow.applications.list_all()
        existing = await self._engine.volumes()
        return BackupContents(
            databases={
                (item.kind, item.identifier): f"Database {item.name} ({item.environment.place})"
                for item in resources
                if item.kind.dump_suffix
            },
            volumes={
                volume: f"Volume {name} of {application.label}"
                for application in applications
                if not application.deleting
                for name, volume in application.volume_names.items()
                if volume in existing  # otherwise it was never deployed
            },
        )


class SaveRemoteBackupsCommandHandler(CommandHandler[SaveRemoteBackupsCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork, open_remote: OpenRemoteBackups, cipher: ICipher) -> None:
        self._uow = uow
        self._open = open_remote
        self._cipher = cipher

    async def handle(self, cmd: SaveRemoteBackupsCommand) -> None:
        async with self._uow:
            old = await self._uow.settings.get(RemoteBackupSettings)
        # The stored key is only for where it was entered, or anyone could have it sent to a server of theirs.
        if cmd.secret_key:
            secret = self._cipher.encrypt(cmd.secret_key)
        elif old and (old.endpoint, old.access_key) == (cmd.endpoint, cmd.access_key):
            secret = old.secret_key
        else:
            raise RemoteRefused("Enter the secret key")
        settings = RemoteBackupSettings(
            endpoint=cmd.endpoint,
            bucket=cmd.bucket,
            folder=cmd.folder,
            region=cmd.region,
            access_key=cmd.access_key,
            secret_key=secret,
            keep=cmd.keep,
        )
        remote = self._open(settings)
        await remote.check()
        found = await remote.list_all()
        async with self._uow:
            await self._uow.settings.put(settings)
            await self._uow.settings.put(RemoteBackupList(items=found))
            await self._uow.jobs.enqueue("backup.copy", key=ALERT, max_attempts=4)
            await self._uow.commit()


class DisconnectRemoteBackupsCommandHandler(CommandHandler[DisconnectRemoteBackupsCommand, None]):
    """The copies stay in the bucket."""

    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DisconnectRemoteBackupsCommand) -> None:
        async with self._uow:
            await self._uow.settings.delete(RemoteBackupSettings)
            await self._uow.settings.delete(RemoteBackupList)
            await set_alert(self._uow, REMOTE_ALERT, None, COPY_FAILED, LINK)
            await self._uow.commit()


class RequestFetchBackupCommandHandler(CommandHandler[RequestFetchBackupCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RequestFetchBackupCommand) -> None:
        async with self._uow:
            known = await self._uow.settings.get(RemoteBackupList) or RemoteBackupList()
            if BackupList(known.items).find(cmd.name) is None:
                raise BackupNotFound("This backup is not in the bucket")
            await self._uow.jobs.enqueue("backup.fetch", {"name": cmd.name}, key=ALERT)
            await self._uow.commit()


class CopyBackupsCommandHandler(CommandHandler[CopyBackupsCommand, None]):
    """Worker only. Uploads every backup the bucket does not have yet, so a missed one is made up for."""

    def __init__(
        self, uow: IOperationsUnitOfWork, store: IBackupStore, open_remote: OpenRemoteBackups
    ) -> None:
        self._uow = uow
        self._store = store
        self._open = open_remote

    async def handle(self, cmd: CopyBackupsCommand) -> None:
        async with self._uow:
            settings = await self._uow.settings.get(RemoteBackupSettings)
        if settings is None:
            return
        try:
            found = await self._copy(self._open(settings), settings.keep)
        except Exception as error:
            async with self._uow:
                await set_alert(self._uow, REMOTE_ALERT, str(error), COPY_FAILED, LINK)
                await self._uow.commit()
            raise
        async with self._uow:
            await set_alert(self._uow, REMOTE_ALERT, None, COPY_FAILED, LINK)
            if await self._uow.settings.get(RemoteBackupSettings):  # else disconnected meanwhile
                await self._uow.settings.put(RemoteBackupList(items=found))
            await self._uow.commit()

    async def _copy(self, remote: IRemoteBackups, keep: int) -> list[Backup]:
        await remote.check()
        there = {backup.name for backup in await remote.list_all()}
        for backup in (await self._store.list_all())[:keep]:
            if backup.name not in there:
                await remote.upload(backup)
        await remote.prune(keep)
        return await remote.list_all()


class FetchBackupCommandHandler(CommandHandler[FetchBackupCommand, None]):
    """Worker only. Restoring it is the same as for any other backup then."""

    def __init__(
        self, uow: IOperationsUnitOfWork, store: IBackupStore, open_remote: OpenRemoteBackups
    ) -> None:
        self._uow = uow
        self._store = store
        self._open = open_remote

    async def handle(self, cmd: FetchBackupCommand) -> None:
        try:
            async with self._uow:
                settings = await self._uow.settings.get(RemoteBackupSettings)
            if settings is None:
                raise RemoteRefused("The bucket was disconnected")
            remote = self._open(settings)
            backup = BackupList(await remote.list_all()).find(cmd.name)
            if backup is None:
                raise BackupNotFound("This backup is not in the bucket any more")
            if BackupList(await self._store.list_all()).find(cmd.name) is None:
                await remote.fetch(backup)
        except Exception as error:
            async with self._uow:
                await emit(self._uow, EventLevel.ERROR, f"Could not fetch {cmd.name}", str(error), LINK)
                await self._uow.commit()
            raise
        await _publish(self._uow, self._store)


@asynccontextmanager
async def paused(engine: IContainerEngine, application_ids: set[ApplicationID]) -> AsyncIterator[None]:
    """Stop the running containers of these applications for a while. Their jobs end, and new ones wait."""
    async with AsyncExitStack() as stack:
        for application_id in sorted(application_ids, key=str):
            await stack.enter_async_context(job_starts[application_id])
        running = [
            container.id
            for application_id in application_ids
            for container in await engine.application_containers(application_id)
            if container.is_running
        ]
        jobs = [
            job for application_id in application_ids for job in await engine.job_containers(application_id)
        ]
        try:
            for container in [*running, *jobs]:
                await engine.stop(container)
            yield
        finally:
            for container in running:
                await engine.start(container)


class RestoreBackupCommandHandler(CommandHandler[RestoreBackupCommand, None]):
    """Worker only. Puts one database or volume back. The applications using it are stopped meanwhile."""

    def __init__(
        self,
        uow: IOperationsUnitOfWork,
        store: IBackupStore,
        engine: IContainerEngine,
        providers: Providers,
        cipher: ICipher,
    ) -> None:
        self._uow = uow
        self._store = store
        self._engine = engine
        self._providers = providers
        self._cipher = cipher

    async def handle(self, cmd: RestoreBackupCommand) -> None:
        backup = BackupList(await self._store.list_all()).find(cmd.name)
        item = backup.item(cmd.path) if backup else None
        if backup is None or item is None:
            raise RestoreFailed("This backup no longer exists")
        try:
            if not await self._store.is_intact(backup, item):
                raise RestoreFailed(f"{item.path} is damaged: its checksum does not match")
            async with content_lock:
                if item.is_database:
                    await self._restore_database(backup, item)
                else:
                    await self._restore_volume(backup, item)
        except Exception as error:
            await self._emit(EventLevel.ERROR, f"Restore failed: {item.label}", str(error))
            raise
        await self._emit(EventLevel.INFO, f"Restored: {item.label}", f"From the backup {backup.name}")

    async def _emit(self, level: EventLevel, title: str, message: str) -> None:
        async with self._uow:
            await emit(self._uow, level, title, message, LINK)
            await self._uow.commit()

    async def _restore_database(self, backup: Backup, item: BackupItem) -> None:
        name, _, suffix = item.path.removeprefix("databases/").partition(".")
        kind = next(kind for kind in ResourceKind if kind.dump_suffix == f".{suffix}")
        async with self._uow:
            resource = await self._uow.resources.get_by_identifier(kind, name)
        if resource is None:
            raise RestoreFailed("The database resource does not exist any more")
        async with paused(self._engine, {user.id for user in resource.users}):
            await self._store.restore_database(backup, item, kind, name)
            # Access rights of the new database.
            await self._providers[resource.kind].provision(name, self._cipher.decrypt(resource.password))

    async def _restore_volume(self, backup: Backup, item: BackupItem) -> None:
        volume = item.path.removeprefix("volumes/").removesuffix(".tar.gz")
        async with self._uow:
            applications = await self._uow.applications.list_all()
        owner = next((item for item in applications if volume in item.volume_names.values()), None)
        if owner is None:
            raise RestoreFailed("The application's volume does not exist any more")
        async with paused(self._engine, {owner.id}):
            await self._store.restore_volume(backup, item, volume)


class ScheduleBackupCommandHandler(CommandHandler[ScheduleBackupCommand, None]):
    """Worker only. Starts the backup of the day, and keeps the published list current."""

    def __init__(self, uow: IOperationsUnitOfWork, store: IBackupStore) -> None:
        self._uow = uow
        self._store = store

    async def handle(self, cmd: ScheduleBackupCommand) -> None:
        await _publish(self._uow, self._store)
        now = clock.now()
        async with self._uow:
            settings = await self._uow.settings.get(BackupSettings) or BackupSettings()
            if not settings.is_due(now):
                return
            this_hour = now.replace(minute=0, second=0, microsecond=0)
            if not await self._uow.jobs.has_created_since("backup.run", this_hour):
                await self._uow.jobs.enqueue("backup.run", key=ALERT, max_attempts=2)
                await self._uow.commit()
