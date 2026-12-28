from datetime import datetime
from typing import Annotated, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AfterValidator, AnyHttpUrl, AwareDatetime, BaseModel, Field, model_validator

from autodeploy.operations.core.application.commands import (
    RequestRestoreCommand,
    SaveAlertPolicyCommand,
    SaveBackupSettingsCommand,
    SaveChannelCommand,
    SaveRemoteBackupsCommand,
)
from autodeploy.operations.core.domain.enums import ChannelKind, EventLevel
from autodeploy.operations.core.domain.ids import ChannelID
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


def _endpoint(value: str) -> str:
    parts = urlsplit(value if "://" in value else f"https://{value}")
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.path.strip("/") or parts.username:
        raise ValueError(
            "enter the address of the storage only, such as https://s3.eu-central-1.amazonaws.com"
        )
    return f"{parts.scheme}://{parts.netloc}"


class RemoteBackups(Response):
    endpoint: Annotated[str, AfterValidator(_endpoint)]
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    folder: str = Field(default="autodeploy", pattern=r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*$", max_length=200)
    region: str = Field(default="us-east-1", pattern=r"^[a-z0-9-]+$", max_length=40)
    access_key: str = Field(min_length=1, max_length=200)
    keep: int = Field(default=30, ge=1, le=3650)


class RemoteBackupsIn(RemoteBackups):
    secret_key: str | None = Field(default=None, max_length=500, repr=False)  # None: keep it

    def to_dto(self) -> SaveRemoteBackupsCommand:
        return SaveRemoteBackupsCommand(**self.model_dump())


class BackupStatus(Response):
    settings: BackupSettings
    backups: list[Backup]
    remote: RemoteBackups | None
    remote_backups: list[Backup]
    running: bool


class RestoreIn(BaseModel):
    path: str

    def to_dto(self, name: str) -> RequestRestoreCommand:
        return RequestRestoreCommand(name=name, path=self.path)


class AlertPolicy(Response):
    paused_until: AwareDatetime | None = None
    remind_hours: int = Field(default=0, ge=0, le=168)
    send_resolved: bool = True
    new_errors: bool = True
    disk_percent: int = Field(default=85, ge=50, le=99)

    def to_dto(self) -> SaveAlertPolicyCommand:
        return SaveAlertPolicyCommand(**self.model_dump())


class ChannelOut(Response):
    id: UUID
    name: str
    kind: ChannelKind
    chat_id: str
    min_level: EventLevel


class AlertSettings(AlertPolicy):
    channels: list[ChannelOut]


class ChannelIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    kind: ChannelKind
    webhook_url: AnyHttpUrl | None = None
    # The pattern keeps the token inside its part of the URL.
    bot_token: str | None = Field(default=None, pattern=r"^[0-9]+:[A-Za-z0-9_-]+$", repr=False)
    chat_id: str = Field(default="", max_length=64)
    min_level: EventLevel = EventLevel.INFO

    @model_validator(mode="after")
    def _has_chat(self) -> Self:
        if self.kind is ChannelKind.TELEGRAM and not self.chat_id:
            raise ValueError("enter the chat id")
        return self

    def to_dto(self, id: UUID | None) -> SaveChannelCommand:
        if self.kind is ChannelKind.TELEGRAM:
            secret = self.bot_token
        else:
            secret = str(self.webhook_url) if self.webhook_url else None
        return SaveChannelCommand(
            channel_id=ChannelID(id) if id else None,
            name=self.name,
            kind=self.kind,
            secret=secret,
            chat_id=self.chat_id if self.kind is ChannelKind.TELEGRAM else "",
            min_level=self.min_level,
        )


class CopyIn(BaseModel):
    url: str = Field(min_length=1, max_length=2000, repr=False)
