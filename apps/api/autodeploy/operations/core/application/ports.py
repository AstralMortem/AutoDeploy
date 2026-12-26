from dataclasses import dataclass
from typing import Protocol

from autodeploy.networking.core.application.ports import INetworkingUnitOfWork
from autodeploy.operations.core.domain.repository import IAuditRepository, IEventRepository
from autodeploy.operations.core.domain.settings import Backup, BackupItem, Channel
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class IEventsUnitOfWork(IUnitOfWork, Protocol):
    """All that raising events needs, so other modules' units of work fit too."""

    @property
    def events(self) -> IEventRepository: ...


class IOperationsUnitOfWork(IResourcesUnitOfWork, INetworkingUnitOfWork, Protocol):
    @property
    def audit(self) -> IAuditRepository: ...


@dataclass(slots=True, frozen=True)
class BackupContents:
    """Name -> description of what to save besides the platform itself."""

    databases: dict[str, str]
    volumes: dict[str, str]


class IBackupStore(Protocol):
    """Worker only. A backup appears only after everything in it was read back successfully."""

    async def create(self, contents: BackupContents) -> Backup: ...

    async def list_all(self) -> list[Backup]:
        """Newest first."""
        ...

    async def remove(self, backup: Backup) -> None: ...
    async def is_intact(self, backup: Backup, item: BackupItem) -> bool: ...

    async def restore_database(self, backup: Backup, item: BackupItem, database: str) -> None:
        """Into a new database that replaces the old one only when it is complete."""
        ...

    async def restore_volume(self, backup: Backup, item: BackupItem, volume: str) -> None: ...


class INotifier(Protocol):
    async def send(self, channel: Channel, secret: str, *, title: str, message: str, text: str) -> None: ...


class ICertificateProbe(Protocol):
    async def problem(self, hostname: str) -> str | None: ...
