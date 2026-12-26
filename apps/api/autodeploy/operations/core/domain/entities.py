from dataclasses import dataclass
from datetime import datetime

from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.ids import AuditEntryID, EventID
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity


@dataclass(slots=True, eq=False)
class Event(IDEntity[EventID]):
    """Something an administrator should know. With a `key` it is an alert that stays open until resolved."""

    level: EventLevel
    title: str
    message: str
    link: str | None  # path in the panel
    key: str | None
    created_at: datetime
    resolved_at: datetime | None = None
    notified_at: datetime | None = None  # None: nobody was told, for example during a pause

    @classmethod
    def create(
        cls, *, level: EventLevel, title: str, message: str, link: str | None, key: str | None
    ) -> Event:
        return cls(
            id=EventID(),
            level=level,
            title=title[:200],
            message=message,
            link=link,
            key=key,
            created_at=clock.now(),
        )

    def resolve(self) -> None:
        self.resolved_at = clock.now()


@dataclass(slots=True, eq=False)
class AuditEntry(IDEntity[AuditEntryID]):
    """Who changed what. Bodies are not kept: they contain passwords and variables."""

    email: str
    ip: str
    method: str
    path: str
    status: int
    created_at: datetime

    @classmethod
    def create(cls, *, email: str, ip: str, method: str, path: str, status: int) -> AuditEntry:
        return cls(
            id=AuditEntryID(),
            email=email,
            ip=ip,
            method=method,
            path=path[:300],
            status=status,
            created_at=clock.now(),
        )
