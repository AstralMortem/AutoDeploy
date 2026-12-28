from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from autodeploy.networking.core.application.ports import INetworkingUnitOfWork
from autodeploy.observability.core.domain.repository import IIssueRepository
from autodeploy.operations.core.domain.repository import IAuditRepository, IEventRepository
from autodeploy.operations.core.domain.settings import Backup, BackupItem, Channel, RemoteBackupSettings
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class IEventsUnitOfWork(IUnitOfWork, Protocol):
    """All that raising events needs, so other modules' units of work fit too."""

    @property
    def events(self) -> IEventRepository: ...


class IOperationsUnitOfWork(IResourcesUnitOfWork, INetworkingUnitOfWork, Protocol):
    @property
    def audit(self) -> IAuditRepository: ...
    @property
    def issues(self) -> IIssueRepository: ...


@dataclass(slots=True, frozen=True)
class BackupContents:
    """Name -> description of what to save besides the platform itself."""

    databases: dict[tuple[ResourceKind, str], str]
    volumes: dict[str, str]


class IBackupStore(Protocol):
    """Worker only. A backup appears only after everything in it was read back successfully."""

    async def create(self, contents: BackupContents) -> Backup: ...

    async def list_all(self) -> list[Backup]:
        """Newest first."""
        ...

    async def remove(self, backup: Backup) -> None: ...
    async def is_intact(self, backup: Backup, item: BackupItem) -> bool: ...

    async def restore_database(self, backup: Backup, item: BackupItem, kind: ResourceKind, name: str) -> None:
        """The old content goes only after the new one was loaded without an error."""
        ...

    async def restore_volume(self, backup: Backup, item: BackupItem, volume: str) -> None: ...


class IRemoteBackups(Protocol):
    """Copies of the backups in a bucket. A copy is listed only when all of it is there."""

    async def check(self) -> None:
        """Raise when the bucket cannot be written, or its folder belongs to another server."""
        ...

    async def list_all(self) -> list[Backup]:
        """Newest first."""
        ...

    async def upload(self, backup: Backup) -> None: ...

    async def prune(self, keep: int) -> None:
        """Remove all but the newest ones, and what is left of interrupted copies."""
        ...

    async def fetch(self, backup: Backup) -> None:
        """Put it back among the backups on this server."""
        ...


type OpenRemoteBackups = Callable[[RemoteBackupSettings], IRemoteBackups]


class INotifier(Protocol):
    async def send(self, channel: Channel, secret: str, *, title: str, message: str, text: str) -> None: ...


class ICertificateProbe(Protocol):
    async def problem(self, hostname: str) -> str | None: ...
