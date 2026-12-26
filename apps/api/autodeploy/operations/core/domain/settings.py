from dataclasses import dataclass, field
from datetime import datetime

from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class Notifications(SettingsDocument):
    KEY = "notifications"

    webhook_url: str = field(repr=False)  # encrypted: such URLs contain a token


@dataclass(slots=True, frozen=True)
class BackupSettings(SettingsDocument):
    KEY = "backup_settings"

    hour: int | None = 3  # UTC; None: no schedule
    keep: int = 7

    def is_due(self, now: datetime) -> bool:
        return self.hour is not None and now.hour == self.hour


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
