from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autodeploy.operations.core.domain.entities import AuditEntry, Event
from autodeploy.operations.core.domain.settings import Backup, BackupSettings, RemoteBackupSettings
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class ListEventsQuery(Query):
    limit: int
    open_only: bool
    projects: frozenset[UUID] | None = None  # None: also those of the server


@dataclass(slots=True, frozen=True)
class ListAuditQuery(Query):
    limit: int


@dataclass(slots=True, frozen=True)
class GetBackupStatusQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class GetAlertSettingsQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class EventResultDTO(QueryResultDTO):
    id: UUID
    created_at: datetime
    level: str
    title: str
    message: str
    link: str | None
    key: str | None
    resolved_at: datetime | None

    @classmethod
    def from_entity(cls, event: Event) -> EventResultDTO:
        return cls(
            id=event.id.value,
            created_at=event.created_at,
            level=event.level.value,
            title=event.title,
            message=event.message,
            link=event.link,
            key=event.key,
            resolved_at=event.resolved_at,
        )


@dataclass(slots=True, frozen=True)
class AuditEntryDTO(QueryResultDTO):
    id: UUID
    created_at: datetime
    email: str
    ip: str
    method: str
    path: str
    status: int

    @classmethod
    def from_entity(cls, entry: AuditEntry) -> AuditEntryDTO:
        return cls(
            id=entry.id.value,
            created_at=entry.created_at,
            email=entry.email,
            ip=entry.ip,
            method=entry.method,
            path=entry.path,
            status=entry.status,
        )


@dataclass(slots=True, frozen=True)
class BackupStatusDTO(QueryResultDTO):
    settings: BackupSettings
    backups: list[Backup]
    remote: RemoteBackupSettings | None
    remote_backups: list[Backup]
    running: bool
