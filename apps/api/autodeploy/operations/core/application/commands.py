from dataclasses import dataclass, field
from datetime import datetime

from autodeploy.operations.core.domain.enums import ChannelKind, EventLevel
from autodeploy.operations.core.domain.ids import ChannelID
from autodeploy.operations.core.domain.settings import BackupSettings
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.shared.core.application.commands import Command, CommandResultDTO


@dataclass(slots=True, frozen=True)
class RecordAuditCommand(Command):
    email: str
    ip: str
    method: str
    path: str
    status: int


@dataclass(slots=True, frozen=True)
class SaveBackupSettingsCommand(Command):
    settings: BackupSettings


@dataclass(slots=True, frozen=True)
class StartBackupCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class RequestRestoreCommand(Command):
    name: str
    path: str


@dataclass(slots=True, frozen=True)
class RunBackupCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class RestoreBackupCommand(Command):
    name: str
    path: str


@dataclass(slots=True, frozen=True)
class ScheduleBackupCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class SaveRemoteBackupsCommand(Command):
    endpoint: str
    bucket: str
    folder: str
    region: str
    access_key: str
    secret_key: str | None = field(repr=False)  # None: keep it
    keep: int


@dataclass(slots=True, frozen=True)
class DisconnectRemoteBackupsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class RequestFetchBackupCommand(Command):
    name: str


@dataclass(slots=True, frozen=True)
class CopyBackupsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class FetchBackupCommand(Command):
    name: str


@dataclass(slots=True, frozen=True)
class SaveAlertPolicyCommand(Command):
    paused_until: datetime | None
    remind_hours: int
    send_resolved: bool
    new_errors: bool
    disk_percent: int


@dataclass(slots=True, frozen=True)
class SaveChannelCommand(Command):
    channel_id: ChannelID | None  # None: a new one
    name: str
    kind: ChannelKind
    secret: str | None = field(repr=False)  # None: keep it
    chat_id: str
    min_level: EventLevel


@dataclass(slots=True, frozen=True)
class DeleteChannelCommand(Command):
    channel_id: ChannelID


@dataclass(slots=True, frozen=True)
class TestChannelCommand(Command):
    channel_id: ChannelID


@dataclass(slots=True, frozen=True)
class SendNotificationCommand(Command):
    channel_id: ChannelID
    level: EventLevel
    title: str
    message: str
    link: str | None


@dataclass(slots=True, frozen=True)
class CheckAlertsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class CheckCertificatesCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class PurgeHistoryCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class RecoverServerCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class RecoveryResultDTO(CommandResultDTO):
    services: int
    applications: int


@dataclass(slots=True, frozen=True)
class RequestCopyCommand(Command):
    resource_id: ResourceID
    url: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class CopyDatabaseCommand(Command):
    resource_id: ResourceID
    url: str = field(repr=False)
