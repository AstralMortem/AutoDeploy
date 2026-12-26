from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AnyHttpUrl, BaseModel, ConfigDict
from sqlalchemy import delete, select

from autodeploy.core.crypto import encrypt
from autodeploy.core.db import Db
from autodeploy.core.errors import AppError, ConflictError, NotFoundError
from autodeploy.core.jobs import Job, enqueue
from autodeploy.identity.auth import current_user, require_admin
from autodeploy.identity.models import Setting
from autodeploy.identity.settings import load, save
from autodeploy.operations.backups import Backup, BackupList, BackupSettings
from autodeploy.operations.events import Notifications, emit
from autodeploy.operations.models import AuditEntry, Event

router = APIRouter(tags=["operations"], dependencies=[Depends(current_user)])
admin = APIRouter(tags=["operations"], dependencies=[Depends(require_admin)])

Limit = Annotated[int, Query(ge=1, le=500)]


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    level: str
    title: str
    message: str
    link: str | None
    key: str | None
    resolved_at: datetime | None


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    email: str
    ip: str
    method: str
    path: str
    status: int


class BackupStatus(BaseModel):
    settings: BackupSettings
    backups: list[Backup]
    running: bool


class RestoreIn(BaseModel):
    path: str


class NotificationsIn(BaseModel):
    webhook_url: AnyHttpUrl


@router.get("/events")
async def list_events(db: Db, limit: Limit = 100, open_only: bool = False) -> list[EventOut]:
    query = select(Event).order_by(Event.id.desc()).limit(limit)
    if open_only:
        query = query.where(Event.key.is_not(None), Event.resolved_at.is_(None))
    return [EventOut.model_validate(row) for row in await db.scalars(query)]


@admin.get("/audit")
async def list_audit(db: Db, limit: Limit = 200) -> list[AuditOut]:
    query = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(limit)
    return [AuditOut.model_validate(row) for row in await db.scalars(query)]


@admin.get("/backups")
async def backup_status(db: Db) -> BackupStatus:
    running = select(Job.id).where(
        Job.kind.in_(("backup.run", "backup.restore")), Job.status.in_(("queued", "running"))
    )
    return BackupStatus(
        settings=await load(db, "backup_settings", BackupSettings) or BackupSettings(),
        backups=(await load(db, "backups", BackupList) or BackupList()).items,
        running=await db.scalar(running.limit(1)) is not None,
    )


@admin.put("/backups/settings", status_code=204)
async def save_backup_settings(body: BackupSettings, db: Db) -> None:
    await save(db, "backup_settings", body)


@admin.post("/backups", status_code=202)
async def start_backup(db: Db) -> None:
    await enqueue(db, "backup.run", key="backup")


@admin.post("/backups/{name}/restore", status_code=202)
async def restore(name: str, body: RestoreIn, db: Db) -> None:
    known = (await load(db, "backups", BackupList) or BackupList()).items
    if not any(item.path == body.path for backup in known if backup.name == name for item in backup.items):
        raise NotFoundError("This backup does not exist")
    if not body.path.startswith(("databases/", "volumes/")):
        raise AppError("The platform itself is restored with scripts/restore.sh")
    await enqueue(db, "backup.restore", {"name": name, "path": body.path}, key="backup")


@admin.get("/settings/notifications")
async def notification_status(db: Db) -> dict[str, bool]:
    return {"configured": await load(db, "notifications", Notifications) is not None}


@admin.put("/settings/notifications", status_code=204)
async def save_notifications(body: NotificationsIn, db: Db) -> None:
    await save(db, "notifications", Notifications(webhook_url=encrypt(str(body.webhook_url))))


@admin.delete("/settings/notifications", status_code=204)
async def remove_notifications(db: Db) -> None:
    await db.execute(delete(Setting).where(Setting.key == "notifications"))


@admin.post("/settings/notifications/test", status_code=202)
async def test_notifications(db: Db) -> None:
    if await load(db, "notifications", Notifications) is None:
        raise ConflictError("Set a webhook URL first")
    await emit(db, "info", "Test notification", "Notifications work.")
