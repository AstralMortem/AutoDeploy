"""Worker only."""

from autodeploy.observability.core.application.commands import (
    AnnounceIssuesCommand,
    CheckAlertRulesCommand,
    PurgeIssuesCommand,
)
from autodeploy.observability.core.application.handlers.alerts import CheckAlertRulesCommandHandler
from autodeploy.observability.core.application.handlers.errors import (
    AnnounceIssuesCommandHandler,
    PurgeIssuesCommandHandler,
)
from autodeploy.observability.presentation.providers import get_telemetry
from autodeploy.shared.infrastructure.jobs import periodic
from autodeploy.unit_of_work import SAUnitOfWork


@periodic(60)
async def check_alert_rules() -> None:
    await CheckAlertRulesCommandHandler(SAUnitOfWork(), get_telemetry()).handle(CheckAlertRulesCommand())


# Not more often: every run can send a message for each application.
@periodic(300)
async def announce_issues() -> None:
    await AnnounceIssuesCommandHandler(SAUnitOfWork()).handle(AnnounceIssuesCommand())


@periodic(24 * 3600)
async def purge_issues() -> None:
    await PurgeIssuesCommandHandler(SAUnitOfWork()).handle(PurgeIssuesCommand())
