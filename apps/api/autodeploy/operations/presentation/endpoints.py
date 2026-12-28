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
from autodeploy.shared.presentation.http.openapi import errors

router = APIRouter(tags=["operations"], dependencies=[Depends(current_user)])
admin = APIRouter(tags=["operations"], dependencies=[Depends(require_admin)])

Limit = Annotated[int, Query(ge=1, le=500)]


@router.get("/events", summary="List events")
async def list_events(
    handler: providers.ListEvents,
    access: CurrentAccess,
    limit: Limit = 100,
    open_only: Annotated[bool, Query(description="Only problems that last")] = False,
) -> list[EventOut]:
    """What happened by itself: failed deployments, crashes, backups, certificates. Newest first, of the
    projects that you see."""
    events = await handler.handle(ListEventsQuery(limit=limit, open_only=open_only, projects=access.projects))
    return [EventOut.from_dto(event) for event in events]


@admin.get("/audit", summary="Read the audit log", responses=errors({403: "Administrators only."}))
async def list_audit(handler: providers.ListAudit, limit: Limit = 200) -> list[AuditOut]:
    """Every request that changed something, newest first. Kept for a year. Administrators only."""
    return [AuditOut.from_dto(entry) for entry in await handler.handle(ListAuditQuery(limit))]


@router.post(
    "/resources/{resource_id}/copy",
    status_code=202,
    summary="Copy a database from another server",
    responses=errors({400: "The address does not fit the kind of database", 409: "The resource is busy"}),
)
async def copy_database(resource_id: UUID, body: CopyIn, handler: providers.RequestCopy) -> None:
    """Replaces the content of this one. In the background; an event tells the end."""
    await handler.handle(RequestCopyCommand(ResourceID(resource_id), body.url))


@admin.get("/backups", summary="List backups", responses=errors({403: "Administrators only."}))
async def backup_status(handler: providers.GetBackupStatus) -> BackupStatus:
    """On this server and in the bucket, with the settings. Administrators only."""
    return BackupStatus.from_dto(await handler.handle(GetBackupStatusQuery()))


@admin.put("/backups/settings", status_code=204, summary="Change the backup schedule")
async def save_backup_settings(body: BackupSettings, handler: providers.SaveBackupSettings) -> None:
    """Administrators only."""
    await handler.handle(body.to_dto())


@admin.put(
    "/backups/remote",
    status_code=204,
    summary="Copy backups to a bucket",
    responses=errors({502: "The storage refused the keys, bucket or folder"}),
)
async def save_remote_backups(body: RemoteBackupsIn, handler: providers.SaveRemoteBackups) -> None:
    """Every backup is then copied to a folder of an S3 bucket. Checks first that it can be written.
    Administrators only."""
    await handler.handle(body.to_dto())


@admin.delete("/backups/remote", status_code=204, summary="Stop copying to the bucket")
async def disconnect_remote_backups(handler: providers.DisconnectRemoteBackups) -> None:
    """The copies stay in the bucket. Administrators only."""
    await handler.handle(DisconnectRemoteBackupsCommand())


@admin.post(
    "/backups/remote/{name}/fetch",
    status_code=202,
    summary="Fetch a backup from the bucket",
    responses=errors({502: "The storage did not answer"}),
)
async def fetch_backup(name: str, handler: providers.RequestFetchBackup) -> None:
    """Downloads it in the background, to restore it from this server. Administrators only."""
    await handler.handle(RequestFetchBackupCommand(name))


@admin.post("/backups", status_code=202, summary="Back up now")
async def start_backup(handler: providers.StartBackup) -> None:
    """In the background. A failure becomes an event. Administrators only."""
    await handler.handle(StartBackupCommand())


@admin.post(
    "/backups/{name}/restore",
    status_code=202,
    summary="Restore one database or volume",
    responses=errors({400: "This part cannot be restored on its own"}),
)
async def restore(name: str, body: RestoreIn, handler: providers.RequestRestore) -> None:
    """Replaces its content with that of the backup, in the background. Applications that use it stop
    meanwhile. A whole server is restored with scripts/restore.sh. Administrators only."""
    await handler.handle(body.to_dto(name))


@admin.get(
    "/settings/alerting", summary="Read the alert settings", responses=errors({403: "Administrators only."})
)
async def get_alert_settings(handler: providers.GetAlertSettings) -> AlertSettings:
    """With the channels, but without their URLs and tokens. Administrators only."""
    return AlertSettings.model_validate(await handler.handle(GetAlertSettingsQuery()))


@admin.put("/settings/alerting", status_code=204, summary="Change the alert settings")
async def save_alert_policy(body: AlertPolicy, handler: providers.SaveAlertPolicy) -> None:
    """For all channels: pause, reminders and what is reported. Administrators only."""
    await handler.handle(body.to_dto())


@admin.post(
    "/settings/alerting/channels",
    status_code=204,
    summary="Add an alert channel",
    responses=errors({400: "The URL or token is missing"}),
)
async def add_channel(body: ChannelIn, handler: providers.SaveChannel) -> None:
    """Administrators only."""
    await handler.handle(body.to_dto(None))


@admin.put(
    "/settings/alerting/channels/{channel_id}",
    status_code=204,
    summary="Change an alert channel",
    responses=errors({400: "The URL or token is missing"}),
)
async def change_channel(channel_id: UUID, body: ChannelIn, handler: providers.SaveChannel) -> None:
    """Without a URL or token the stored one is kept. Administrators only."""
    await handler.handle(body.to_dto(channel_id))


@admin.delete("/settings/alerting/channels/{channel_id}", status_code=204, summary="Delete an alert channel")
async def delete_channel(channel_id: UUID, handler: providers.DeleteChannel) -> None:
    """Administrators only."""
    await handler.handle(DeleteChannelCommand(ChannelID(channel_id)))


@admin.post(
    "/settings/alerting/channels/{channel_id}/test",
    status_code=204,
    summary="Send a test message",
    responses=errors({502: "The message could not be delivered"}),
)
async def test_channel(channel_id: UUID, handler: providers.TestChannel) -> None:
    """Administrators only."""
    await handler.handle(TestChannelCommand(ChannelID(channel_id)))
