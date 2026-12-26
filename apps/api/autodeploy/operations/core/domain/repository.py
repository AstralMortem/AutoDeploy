from datetime import datetime
from typing import Protocol

from autodeploy.operations.core.domain.entities import AuditEntry, Event
from autodeploy.operations.core.domain.ids import AuditEntryID, EventID
from autodeploy.shared.core.domain.repository import IRepository


class IEventRepository(IRepository[Event, EventID], Protocol):
    async def get_open(self, key: str) -> Event | None: ...
    async def list_open_keys(self, prefix: str) -> set[str]: ...
    async def list_newest(self, limit: int, *, open_only: bool) -> list[Event]: ...

    async def purge(self, before: datetime) -> None:
        """Open alerts stay, however old."""
        ...


class IAuditRepository(IRepository[AuditEntry, AuditEntryID], Protocol):
    async def list_newest(self, limit: int) -> list[AuditEntry]: ...
    async def purge(self, before: datetime) -> None: ...
