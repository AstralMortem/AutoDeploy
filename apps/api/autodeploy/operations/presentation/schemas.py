from datetime import datetime
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, Field

from autodeploy.operations.core.application.commands import (
    RequestRestoreCommand,
    SaveBackupSettingsCommand,
    SaveNotificationsCommand,
)
from autodeploy.operations.core.domain.settings import BackupSettings as BackupSettingsDocument
from autodeploy.shared.presentation.http.schemas import Response


class EventOut(Response):
    id: UUID
    created_at: datetime
    level: str
    title: str
    message: str
    link: str | None
    key: str | None
    resolved_at: datetime | None


class AuditOut(Response):
    id: UUID
    created_at: datetime
    email: str
    ip: str
    method: str
    path: str
    status: int


class BackupSettings(Response):
    """Stored in settings under "backup_settings"."""

    hour: int | None = Field(default=3, ge=0, le=23)  # UTC; None: no schedule
    keep: int = Field(default=7, ge=1, le=365)

    def to_dto(self) -> SaveBackupSettingsCommand:
        return SaveBackupSettingsCommand(BackupSettingsDocument(hour=self.hour, keep=self.keep))


class BackupItem(Response):
    path: str
    label: str
    size: int
    sha256: str


class Backup(Response):
    name: str
    created_at: datetime
    items: list[BackupItem]


class BackupStatus(Response):
    settings: BackupSettings
    backups: list[Backup]
    running: bool


class RestoreIn(BaseModel):
    path: str

    def to_dto(self, name: str) -> RequestRestoreCommand:
        return RequestRestoreCommand(name=name, path=self.path)


class NotificationsIn(BaseModel):
    webhook_url: AnyHttpUrl

    def to_dto(self) -> SaveNotificationsCommand:
        return SaveNotificationsCommand(str(self.webhook_url))
