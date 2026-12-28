from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from autodeploy.identity.presentation.security import CurrentAccess, current_user, require_admin
from autodeploy.operations.core.application.commands import (
    DeleteChannelCommand,
    DisconnectRemoteBackupsCommand,
    RequestCopyCommand,
    RequestFetchBackupCommand,
    StartBackupCommand,
    TestChannelCommand,
)
from autodeploy.operations.core.application.queries import (
    GetAlertSettingsQuery,
    GetBackupStatusQuery,
    ListAuditQuery,
    ListEventsQuery,
)
from autodeploy.operations.core.domain.ids import ChannelID
from autodeploy.operations.presentation import providers
from autodeploy.operations.presentation.schemas import (
    AlertPolicy,
    AlertSettings,
    AuditOut,
    BackupSettings,
    BackupStatus,
    ChannelIn,
    CopyIn,
    EventOut,
    RemoteBackupsIn,
    RestoreIn,
)
from autodeploy.resources.core.domain.ids import ResourceID

router = APIRouter(tags=["operations"], dependencies=[Depends(current_user)])
admin = APIRouter(tags=["operations"], dependencies=[Depends(require_admin)])

Limit = Annotated[int, Query(ge=1, le=500)]


@router.get("/events")
async def list_events(
    handler: providers.ListEvents, access: CurrentAccess, limit: Limit = 100, open_only: bool = False
) -> list[EventOut]:
    events = await handler.handle(ListEventsQuery(limit=limit, open_only=open_only, projects=access.projects))
    return [EventOut.from_dto(event) for event in events]


@admin.get("/audit")
async def list_audit(handler: providers.ListAudit, limit: Limit = 200) -> list[AuditOut]:
    return [AuditOut.from_dto(entry) for entry in await handler.handle(ListAuditQuery(limit))]


@router.post("/resources/{resource_id}/copy", status_code=202)
async def copy_database(resource_id: UUID, body: CopyIn, handler: providers.RequestCopy) -> None:
    """Replace the content of a database with that of one on another server. An event tells the end."""
    await handler.handle(RequestCopyCommand(ResourceID(resource_id), body.url))


@admin.get("/backups")
async def backup_status(handler: providers.GetBackupStatus) -> BackupStatus:
    return BackupStatus.from_dto(await handler.handle(GetBackupStatusQuery()))


@admin.put("/backups/settings", status_code=204)
async def save_backup_settings(body: BackupSettings, handler: providers.SaveBackupSettings) -> None:
    await handler.handle(body.to_dto())


@admin.put("/backups/remote", status_code=204)
async def save_remote_backups(body: RemoteBackupsIn, handler: providers.SaveRemoteBackups) -> None:
    """Copy every backup to a folder of an S3 bucket. Checks that it can be written."""
    await handler.handle(body.to_dto())


@admin.delete("/backups/remote", status_code=204)
async def disconnect_remote_backups(handler: providers.DisconnectRemoteBackups) -> None:
    """The copies stay in the bucket."""
    await handler.handle(DisconnectRemoteBackupsCommand())


@admin.post("/backups/remote/{name}/fetch", status_code=202)
async def fetch_backup(name: str, handler: providers.RequestFetchBackup) -> None:
    """Download a backup from the bucket, to restore it."""
    await handler.handle(RequestFetchBackupCommand(name))


@admin.post("/backups", status_code=202)
async def start_backup(handler: providers.StartBackup) -> None:
    await handler.handle(StartBackupCommand())


@admin.post("/backups/{name}/restore", status_code=202)
async def restore(name: str, body: RestoreIn, handler: providers.RequestRestore) -> None:
    await handler.handle(body.to_dto(name))


@admin.get("/settings/alerting")
async def get_alert_settings(handler: providers.GetAlertSettings) -> AlertSettings:
    return AlertSettings.model_validate(await handler.handle(GetAlertSettingsQuery()))


@admin.put("/settings/alerting", status_code=204)
async def save_alert_policy(body: AlertPolicy, handler: providers.SaveAlertPolicy) -> None:
    await handler.handle(body.to_dto())


@admin.post("/settings/alerting/channels", status_code=204)
async def add_channel(body: ChannelIn, handler: providers.SaveChannel) -> None:
    await handler.handle(body.to_dto(None))


@admin.put("/settings/alerting/channels/{channel_id}", status_code=204)
async def change_channel(channel_id: UUID, body: ChannelIn, handler: providers.SaveChannel) -> None:
    await handler.handle(body.to_dto(channel_id))


@admin.delete("/settings/alerting/channels/{channel_id}", status_code=204)
async def delete_channel(channel_id: UUID, handler: providers.DeleteChannel) -> None:
    await handler.handle(DeleteChannelCommand(ChannelID(channel_id)))


@admin.post("/settings/alerting/channels/{channel_id}/test", status_code=204)
async def test_channel(channel_id: UUID, handler: providers.TestChannel) -> None:
    await handler.handle(TestChannelCommand(ChannelID(channel_id)))
