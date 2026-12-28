from datetime import timedelta
from uuid import UUID

from autodeploy.observability.core.domain.enums import IssueStatus
from autodeploy.operations.core.application.commands import PurgeHistoryCommand, RecordAuditCommand
from autodeploy.operations.core.application.ports import IOperationsUnitOfWork
from autodeploy.operations.core.application.queries import (
    AuditEntryDTO,
    EventResultDTO,
    ListAuditQuery,
    ListEventsQuery,
)
from autodeploy.operations.core.domain.entities import AuditEntry, Event
from autodeploy.projects.core.application.services import visible_applications
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.domain import clock


class ListEventsQueryHandler(QueryHandler[ListEventsQuery, list[EventResultDTO]]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListEventsQuery) -> list[EventResultDTO]:
        async with self._uow:
            if query.projects is None:
                events = await self._uow.events.list_newest(query.limit, open_only=query.open_only)
            else:
                events = await self._of_projects(query, query.projects)
        return [EventResultDTO.from_entity(event) for event in events]

    async def _of_projects(self, query: ListEventsQuery, projects: frozenset[UUID]) -> list[Event]:
        applications = {item.id for item in await visible_applications(self._uow, projects)}
        links = {f"/projects/{id}" for id in projects} | {f"/applications/{id}" for id in applications}
        # shortcut: looks through the newest 500 of all projects, store the project with the event if that
        # is too few.
        events = await self._uow.events.list_newest(500, open_only=query.open_only)
        issues = await self._uow.issues.list_newest(
            500, status=IssueStatus.OPEN, application_ids=applications
        )
        links |= {f"/errors/{issue.id}" for issue in issues}
        deployments = await self._uow.deployments.list_newest(500, among=applications)
        links |= {f"/deployments/{deployment.id}" for deployment in deployments}
        # What the link leads to. Others, such as a full disk, are for administrators.
        return [event for event in events if "/".join((event.link or "").split("/")[:3]) in links][
            : query.limit
        ]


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
