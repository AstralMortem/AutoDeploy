from dataclasses import dataclass, field

from autodeploy.operations.core.domain.settings import BackupSettings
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
class SaveNotificationsCommand(Command):
    webhook_url: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class RemoveNotificationsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class SendTestNotificationCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class SendNotificationCommand(Command):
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
