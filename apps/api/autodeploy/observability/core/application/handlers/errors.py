from datetime import timedelta

from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.observability.core.application.commands import (
    AnnounceIssuesCommand,
    PurgeIssuesCommand,
    RecordErrorsCommand,
    SetIssueStatusCommand,
)
from autodeploy.observability.core.application.exceptions import IssueNotFound
from autodeploy.observability.core.application.ports import IObservabilityUnitOfWork
from autodeploy.observability.core.application.queries import (
    ErrorSetupDTO,
    GetErrorSetupQuery,
    GetIssueQuery,
    IssueDetailsDTO,
    IssueResultDTO,
    ListIssuesQuery,
)
from autodeploy.observability.core.application.services import error_dsn
from autodeploy.observability.core.domain.entities import Issue
from autodeploy.observability.core.domain.enums import IssueLevel
from autodeploy.observability.core.domain.ids import IssueID
from autodeploy.observability.core.domain.reports import read_report
from autodeploy.operations.core.application.services import alert_settings, emit
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.projects.core.application.services import get_application, visible_applications
from autodeploy.projects.core.domain.entities import Application
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain import clock

KEEP_DAYS = 30
MAX_ISSUES = 200  # in one answer
# Those worth a notification.
_LEVELS = {
    IssueLevel.FATAL: EventLevel.ERROR,
    IssueLevel.ERROR: EventLevel.ERROR,
    IssueLevel.WARNING: EventLevel.WARNING,
}


class _IssueHandler:
    def __init__(self, uow: IObservabilityUnitOfWork) -> None:
        self._uow = uow

    async def _get(self, id: IssueID) -> Issue:
        issue = await self._uow.issues.get(id)
        if issue is None:
            raise IssueNotFound("This error is gone. Errors not seen for 30 days are deleted")
        return issue


class RecordErrorsCommandHandler(_IssueHandler, CommandHandler[RecordErrorsCommand, None]):
    async def handle(self, cmd: RecordErrorsCommand) -> None:
        async with self._uow:
            await get_application(self._uow, cmd.application_id)
            for event in cmd.events:
                await self._uow.issues.record(cmd.application_id, read_report(event), clock.now())
            await self._uow.commit()


class SetIssueStatusCommandHandler(_IssueHandler, CommandHandler[SetIssueStatusCommand, None]):
    async def handle(self, cmd: SetIssueStatusCommand) -> None:
        async with self._uow:
            issue = await self._get(cmd.issue_id)
            issue.set_status(cmd.status)
            await self._uow.issues.update(issue)
            await self._uow.commit()


class PurgeIssuesCommandHandler(_IssueHandler, CommandHandler[PurgeIssuesCommand, None]):
    async def handle(self, cmd: PurgeIssuesCommand) -> None:
        async with self._uow:
            await self._uow.issues.purge(clock.now() - timedelta(days=KEEP_DAYS))
            await self._uow.commit()


class AnnounceIssuesCommandHandler(_IssueHandler, CommandHandler[AnnounceIssuesCommand, None]):
    """One notification per application for all its new errors, however many there are."""

    async def handle(self, cmd: AnnounceIssuesCommand) -> None:
        async with self._uow:
            issues = [issue for issue in await self._uow.issues.take_unannounced() if issue.level in _LEVELS]
            if issues and (await alert_settings(self._uow)).new_errors:
                ids = {issue.application_id for issue in issues}
                for application in await self._uow.applications.list_by_ids(ids):
                    await self._announce(
                        application, [issue for issue in issues if issue.application_id == application.id]
                    )
            await self._uow.commit()

    async def _announce(self, application: Application, issues: list[Issue]) -> None:
        level = max((_LEVELS[issue.level] for issue in issues), key=lambda level: level.rank)
        if len(issues) == 1:
            title, message = f"New error in {application.label}", issues[0].title
            link = f"/errors/{issues[0].id}"
        else:
            title, link = (
                f"{len(issues)} new errors in {application.label}",
                f"/applications/{application.id}",
            )
            message = "\n".join(issue.title for issue in issues[:5])
        await emit(self._uow, level, title, message, link)


class ListIssuesQueryHandler(_IssueHandler, QueryHandler[ListIssuesQuery, list[IssueResultDTO]]):
    async def handle(self, query: ListIssuesQuery) -> list[IssueResultDTO]:
        async with self._uow:
            chosen = None
            if query.application_id:
                chosen = {query.application_id}
            if query.environment_id:
                members = {item.id for item in await self._uow.applications.list_in([query.environment_id])}
                chosen = members & chosen if chosen else members
            if query.projects is not None:
                visible = {item.id for item in await visible_applications(self._uow, query.projects)}
                chosen = visible if chosen is None else visible & chosen
            issues = await self._uow.issues.list_newest(
                MAX_ISSUES, status=query.status, application_ids=chosen
            )
            applications = await self._uow.applications.list_by_ids(
                {issue.application_id for issue in issues}
            )
        by_id = {application.id: application for application in applications}
        return [IssueResultDTO.from_entity(issue, by_id[issue.application_id]) for issue in issues]


class GetIssueQueryHandler(_IssueHandler, QueryHandler[GetIssueQuery, IssueDetailsDTO]):
    async def handle(self, query: GetIssueQuery) -> IssueDetailsDTO:
        async with self._uow:
            issue = await self._get(query.issue_id)
            application = await get_application(self._uow, issue.application_id)
            events = await self._uow.issues.list_events(issue.id)
        return IssueDetailsDTO(issue=IssueResultDTO.from_entity(issue, application), events=events)


class GetErrorSetupQueryHandler(QueryHandler[GetErrorSetupQuery, ErrorSetupDTO]):
    def __init__(self, uow: IObservabilityUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, query: GetErrorSetupQuery) -> ErrorSetupDTO:
        async with self._uow:
            application = await get_application(self._uow, query.application_id)
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
        public = None
        if settings.platform_domain:
            public = error_dsn(self._cipher, application.id, f"https://{settings.platform_domain}")
        return ErrorSetupDTO(dsn=error_dsn(self._cipher, application.id), public_dsn=public)
