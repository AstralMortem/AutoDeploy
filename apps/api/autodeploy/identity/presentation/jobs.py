"""Worker only."""

from autodeploy.identity.core.application.commands import PurgeSessionsCommand
from autodeploy.identity.core.application.handlers.sessions import PurgeSessionsCommandHandler
from autodeploy.shared.infrastructure.jobs import periodic
from autodeploy.unit_of_work import SAUnitOfWork


@periodic(3600)
async def purge_sessions() -> None:
    await PurgeSessionsCommandHandler(SAUnitOfWork()).handle(PurgeSessionsCommand())
