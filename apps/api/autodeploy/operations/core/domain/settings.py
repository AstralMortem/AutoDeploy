from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from autodeploy.operations.core.domain.enums import ChannelKind, EventLevel
from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class Channel:
    """Where notifications go."""

    id: UUID
    name: str
    kind: ChannelKind
    secret: str = field(repr=False)  # encrypted: the URL of a webhook, or the token of a Telegram bot
    chat_id: str = ""  # Telegram only
    min_level: EventLevel = EventLevel.INFO


@dataclass(slots=True, frozen=True)
class AlertSettings(SettingsDocument):
    """Applies to every alert, whatever raised it."""

    KEY = "alerting"

    channels: list[Channel] = field(default_factory=list)
    paused_until: datetime | None = None
    remind_hours: int = 0  # 0: say it once
    send_resolved: bool = True
    new_errors: bool = True
    disk_percent: int = 85

    def channel(self, id: UUID) -> Channel | None:
        return next((channel for channel in self.channels if channel.id == id), None)

    def receivers(self, level: EventLevel, now: datetime) -> list[Channel]:
        if self.paused_until and now < self.paused_until:
            return []
        return [channel for channel in self.channels if level.rank >= channel.min_level.rank]


@dataclass(slots=True, frozen=True)
class BackupSettings(SettingsDocument):
    KEY = "backup_settings"

    hour: int | None = 3  # UTC; None: no schedule
    keep: int = 7

    def is_due(self, now: datetime) -> bool:
        return self.hour is not None and now.hour == self.hour


@dataclass(slots=True, frozen=True)
class RemoteBackupSettings(SettingsDocument):
    """An S3 bucket that gets a copy of every backup."""

    KEY = "backup_remote"

    endpoint: str  # with https://
    bucket: str
    folder: str
    region: str
    access_key: str
    secret_key: str = field(repr=False)  # encrypted
    keep: int = 30


@dataclass(slots=True, frozen=True)
class BackupItem:
    path: str
    label: str
    size: int
    sha256: str

    @property
    def is_database(self) -> bool:
        return self.path.startswith("databases/")

    @property
    def is_volume(self) -> bool:
        return self.path.startswith("volumes/")


@dataclass(slots=True, frozen=True)
class Backup:
    name: str
    created_at: datetime
    items: list[BackupItem]

    def item(self, path: str) -> BackupItem | None:
        return next((item for item in self.items if item.path == path), None)


@dataclass(slots=True, frozen=True)
class BackupList(SettingsDocument):
    """What is on disk, reported for the API, which cannot see it."""

    KEY = "backups"

    items: list[Backup] = field(default_factory=list)

    def find(self, name: str) -> Backup | None:
        return next((backup for backup in self.items if backup.name == name), None)


@dataclass(slots=True, frozen=True)
class RemoteBackupList(SettingsDocument):
    """What was in the bucket after the last copy."""

    KEY = "remote_backups"

    items: list[Backup] = field(default_factory=list)
