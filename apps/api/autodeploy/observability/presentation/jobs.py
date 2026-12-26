"""Worker only."""

from autodeploy.observability.core.application.commands import PurgeIssuesCommand
from autodeploy.observability.core.application.handlers.errors import PurgeIssuesCommandHandler
from autodeploy.shared.infrastructure.jobs import periodic
from autodeploy.unit_of_work import SAUnitOfWork


@periodic(24 * 3600)
async def purge_issues() -> None:
    await PurgeIssuesCommandHandler(SAUnitOfWork()).handle(PurgeIssuesCommand())
