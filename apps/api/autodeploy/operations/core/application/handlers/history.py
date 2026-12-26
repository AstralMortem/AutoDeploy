from datetime import timedelta

from autodeploy.operations.core.application.commands import PurgeHistoryCommand, RecordAuditCommand
from autodeploy.operations.core.application.ports import IOperationsUnitOfWork
from autodeploy.operations.core.application.queries import (
    AuditEntryDTO,
    EventResultDTO,
    ListAuditQuery,
    ListEventsQuery,
)
from autodeploy.operations.core.domain.entities import AuditEntry
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.domain import clock


class ListEventsQueryHandler(QueryHandler[ListEventsQuery, list[EventResultDTO]]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListEventsQuery) -> list[EventResultDTO]:
        async with self._uow:
            events = await self._uow.events.list_newest(query.limit, open_only=query.open_only)
        return [EventResultDTO.from_entity(event) for event in events]


class ListAuditQueryHandler(QueryHandler[ListAuditQuery, list[AuditEntryDTO]]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListAuditQuery) -> list[AuditEntryDTO]:
        async with self._uow:
            entries = await self._uow.audit.list_newest(query.limit)
        return [AuditEntryDTO.from_entity(entry) for entry in entries]


class RecordAuditCommandHandler(CommandHandler[RecordAuditCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RecordAuditCommand) -> None:
        entry = AuditEntry.create(
            email=cmd.email, ip=cmd.ip, method=cmd.method, path=cmd.path, status=cmd.status
        )
        async with self._uow:
            await self._uow.audit.add(entry)
            await self._uow.commit()


class PurgeHistoryCommandHandler(CommandHandler[PurgeHistoryCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: PurgeHistoryCommand) -> None:
        now = clock.now()
        async with self._uow:
            await self._uow.deployment_logs.purge(now - timedelta(days=30))
            await self._uow.jobs.purge(now - timedelta(days=7))
            await self._uow.audit.purge(now - timedelta(days=365))
            await self._uow.events.purge(now - timedelta(days=90))
            await self._uow.commit()
