from typing import Annotated

from fastapi import APIRouter, Depends, Query

from autodeploy.identity.presentation.security import current_user, require_admin
from autodeploy.operations.core.application.commands import (
    RemoveNotificationsCommand,
    SendTestNotificationCommand,
    StartBackupCommand,
)
from autodeploy.operations.core.application.queries import (
    GetBackupStatusQuery,
    HasNotificationsQuery,
    ListAuditQuery,
    ListEventsQuery,
)
from autodeploy.operations.presentation import providers
from autodeploy.operations.presentation.schemas import (
    AuditOut,
    BackupSettings,
    BackupStatus,
    EventOut,
    NotificationsIn,
    RestoreIn,
)

router = APIRouter(tags=["operations"], dependencies=[Depends(current_user)])
admin = APIRouter(tags=["operations"], dependencies=[Depends(require_admin)])

Limit = Annotated[int, Query(ge=1, le=500)]


@router.get("/events")
async def list_events(
    handler: providers.ListEvents, limit: Limit = 100, open_only: bool = False
) -> list[EventOut]:
    events = await handler.handle(ListEventsQuery(limit=limit, open_only=open_only))
    return [EventOut.from_dto(event) for event in events]


@admin.get("/audit")
async def list_audit(handler: providers.ListAudit, limit: Limit = 200) -> list[AuditOut]:
    return [AuditOut.from_dto(entry) for entry in await handler.handle(ListAuditQuery(limit))]


@admin.get("/backups")
async def backup_status(handler: providers.GetBackupStatus) -> BackupStatus:
    return BackupStatus.from_dto(await handler.handle(GetBackupStatusQuery()))


@admin.put("/backups/settings", status_code=204)
async def save_backup_settings(body: BackupSettings, handler: providers.SaveBackupSettings) -> None:
    await handler.handle(body.to_dto())


@admin.post("/backups", status_code=202)
async def start_backup(handler: providers.StartBackup) -> None:
    await handler.handle(StartBackupCommand())


@admin.post("/backups/{name}/restore", status_code=202)
async def restore(name: str, body: RestoreIn, handler: providers.RequestRestore) -> None:
    await handler.handle(body.to_dto(name))


@admin.get("/settings/notifications")
async def notification_status(handler: providers.HasNotifications) -> dict[str, bool]:
    return {"configured": await handler.handle(HasNotificationsQuery())}


@admin.put("/settings/notifications", status_code=204)
async def save_notifications(body: NotificationsIn, handler: providers.SaveNotifications) -> None:
    await handler.handle(body.to_dto())


@admin.delete("/settings/notifications", status_code=204)
async def remove_notifications(handler: providers.RemoveNotifications) -> None:
    await handler.handle(RemoveNotificationsCommand())


@admin.post("/settings/notifications/test", status_code=202)
async def test_notifications(handler: providers.SendTestNotification) -> None:
    await handler.handle(SendTestNotificationCommand())
