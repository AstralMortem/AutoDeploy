from datetime import datetime

from sqlalchemy import delete, or_, select

from autodeploy.operations.core.domain.entities import AuditEntry, Event
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.ids import AuditEntryID, EventID
from autodeploy.operations.core.domain.repository import IAuditRepository, IEventRepository
from autodeploy.operations.infrastructure.orm import AuditEntryORM, EventORM
from autodeploy.shared.infrastructure.db.repository import BaseSARepository


class SAEventRepository(BaseSARepository[Event, EventORM, EventID], IEventRepository):
    orm_model = EventORM

    def map_to_entity(self, model: EventORM) -> Event:
        return Event(
            id=EventID(model.id),
            level=EventLevel(model.level),
            title=model.title,
            message=model.message,
            link=model.link,
            key=model.key,
            created_at=model.created_at,
            resolved_at=model.resolved_at,
            notified_at=model.notified_at,
        )

    def update_model(self, model: EventORM, entity: Event) -> None:
        model.level = entity.level.value
        model.title = entity.title
        model.message = entity.message
        model.link = entity.link
        model.key = entity.key
        model.created_at = entity.created_at
        model.resolved_at = entity.resolved_at
        model.notified_at = entity.notified_at

    async def get_open(self, key: str) -> Event | None:
        return await self._first(select(EventORM).where(EventORM.key == key, EventORM.resolved_at.is_(None)))

    async def list_open_keys(self, prefix: str) -> set[str]:
        query = select(EventORM.key).where(EventORM.key.startswith(prefix), EventORM.resolved_at.is_(None))
        return {key for key in await self._session.scalars(query) if key}

    async def list_newest(self, limit: int, *, open_only: bool) -> list[Event]:
        query = select(EventORM).order_by(EventORM.id.desc()).limit(limit)
        if open_only:
            query = query.where(EventORM.key.is_not(None), EventORM.resolved_at.is_(None))
        return await self._all(query)

    async def purge(self, before: datetime) -> None:
        closed = or_(EventORM.key.is_(None), EventORM.resolved_at.is_not(None))
        await self._session.execute(delete(EventORM).where(closed, EventORM.created_at < before))


class SAAuditRepository(BaseSARepository[AuditEntry, AuditEntryORM, AuditEntryID], IAuditRepository):
    orm_model = AuditEntryORM

    def map_to_entity(self, model: AuditEntryORM) -> AuditEntry:
        return AuditEntry(
            id=AuditEntryID(model.id),
            email=model.email,
            ip=model.ip,
            method=model.method,
            path=model.path,
            status=model.status,
            created_at=model.created_at,
        )

    def update_model(self, model: AuditEntryORM, entity: AuditEntry) -> None:
        model.email = entity.email
        model.ip = entity.ip
        model.method = entity.method
        model.path = entity.path
        model.status = entity.status
        model.created_at = entity.created_at

    async def list_newest(self, limit: int) -> list[AuditEntry]:
        return await self._all(select(AuditEntryORM).order_by(AuditEntryORM.id.desc()).limit(limit))

    async def purge(self, before: datetime) -> None:
        await self._session.execute(delete(AuditEntryORM).where(AuditEntryORM.created_at < before))
