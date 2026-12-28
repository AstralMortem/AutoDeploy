"""Worker only."""

from typing import Any
from uuid import UUID

from autodeploy.operations.core.application.commands import (
    CheckAlertsCommand,
    CheckCertificatesCommand,
    CopyBackupsCommand,
    CopyDatabaseCommand,
    FetchBackupCommand,
    PurgeHistoryCommand,
    RestoreBackupCommand,
    RunBackupCommand,
    ScheduleBackupCommand,
    SendNotificationCommand,
)
from autodeploy.operations.core.application.handlers.alerts import (
    CheckAlertsCommandHandler,
    CheckCertificatesCommandHandler,
)
from autodeploy.operations.core.application.handlers.backups import (
    CopyBackupsCommandHandler,
    FetchBackupCommandHandler,
    RestoreBackupCommandHandler,
    RunBackupCommandHandler,
    ScheduleBackupCommandHandler,
)
from autodeploy.operations.core.application.handlers.copies import CopyDatabaseCommandHandler
from autodeploy.operations.core.application.handlers.history import PurgeHistoryCommandHandler
from autodeploy.operations.core.application.handlers.notifications import SendNotificationCommandHandler
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.ids import ChannelID
from autodeploy.operations.infrastructure.backups import DiskBackupStore
from autodeploy.operations.infrastructure.certificates import TraefikCertificateProbe
from autodeploy.operations.infrastructure.notifier import HttpNotifier
from autodeploy.operations.infrastructure.remote_backups import open_remote
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.resources.presentation.providers import get_databases, get_providers
from autodeploy.runtime.presentation.worker_providers import get_engine
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.jobs import JobContext, job, periodic
from autodeploy.unit_of_work import SAUnitOfWork


def get_backup_store() -> DiskBackupStore:
    config = get_config()
    return DiskBackupStore(config.home_dir, config.database_url, get_databases())


@job("backup.run")
async def run_backup(ctx: JobContext) -> dict[str, Any]:
    handler = RunBackupCommandHandler(SAUnitOfWork(), get_backup_store(), get_engine())
    return {"name": await handler.handle(RunBackupCommand())}


@job("backup.restore")
async def restore_backup(ctx: JobContext) -> None:
    handler = RestoreBackupCommandHandler(
        SAUnitOfWork(), get_backup_store(), get_engine(), get_providers(), get_cipher()
    )
    await handler.handle(RestoreBackupCommand(name=ctx.payload["name"], path=ctx.payload["path"]))


@job("database.copy")
async def copy_database(ctx: JobContext) -> None:
    handler = CopyDatabaseCommandHandler(
        SAUnitOfWork(), get_engine(), get_databases(), get_cipher(), get_config().home_dir
    )
    url = get_cipher().decrypt(ctx.payload["url"])
    await handler.handle(CopyDatabaseCommand(ResourceID(UUID(ctx.payload["resource_id"])), url))


@job("backup.copy")
async def copy_backups(ctx: JobContext) -> None:
    await CopyBackupsCommandHandler(SAUnitOfWork(), get_backup_store(), open_remote).handle(
        CopyBackupsCommand()
    )


@job("backup.fetch")
async def fetch_backup(ctx: JobContext) -> None:
    await FetchBackupCommandHandler(SAUnitOfWork(), get_backup_store(), open_remote).handle(
        FetchBackupCommand(ctx.payload["name"])
    )


@periodic(300)
async def schedule() -> None:
    await ScheduleBackupCommandHandler(SAUnitOfWork(), get_backup_store()).handle(ScheduleBackupCommand())


@job("notification.send")
async def send(ctx: JobContext) -> None:
    command = SendNotificationCommand(
        channel_id=ChannelID(UUID(ctx.payload["channel"])),
        level=EventLevel(ctx.payload["level"]),
        title=ctx.payload["title"],
        message=ctx.payload["message"],
        link=ctx.payload["link"],
    )
    await SendNotificationCommandHandler(SAUnitOfWork(), HttpNotifier(), get_cipher()).handle(command)


@periodic(60)
async def check_alerts() -> None:
    await CheckAlertsCommandHandler(SAUnitOfWork()).handle(CheckAlertsCommand())


@periodic(3600)
async def check_certificates() -> None:
    handler = CheckCertificatesCommandHandler(SAUnitOfWork(), TraefikCertificateProbe())
    await handler.handle(CheckCertificatesCommand())


@periodic(24 * 3600)
async def purge() -> None:
    await PurgeHistoryCommandHandler(SAUnitOfWork()).handle(PurgeHistoryCommand())
