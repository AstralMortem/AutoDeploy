"""Worker only."""

from uuid import UUID

from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.github.core.application.commands import (
    ApplyInstallationCommand,
    ApplyPushCommand,
    ClosePreviewsCommand,
    PurgeEventsCommand,
    RenameRepositoryCommand,
    ReportDeploymentCommand,
    SweepPreviewsCommand,
    UpdatePreviewsCommand,
)
from autodeploy.github.core.application.handlers.previews import (
    ClosePreviewsCommandHandler,
    SweepPreviewsCommandHandler,
    UpdatePreviewsCommandHandler,
)
from autodeploy.github.core.application.handlers.reports import ReportDeploymentCommandHandler
from autodeploy.github.core.application.handlers.webhooks import (
    ApplyInstallationCommandHandler,
    ApplyPushCommandHandler,
    PurgeEventsCommandHandler,
    RenameRepositoryCommandHandler,
)
from autodeploy.github.core.domain.entities import DeliveryID, Installation, InstallationID
from autodeploy.github.presentation.providers import get_github
from autodeploy.resources.presentation.providers import get_providers
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.jobs import JobContext, job, periodic
from autodeploy.unit_of_work import SAUnitOfWork


@job("github.event")
async def handle_event(ctx: JobContext) -> None:
    data = ctx.payload
    delivery_id, uow = DeliveryID(data["delivery_id"]), SAUnitOfWork()
    match data["event"]:
        case "push":
            push = ApplyPushCommand(
                delivery_id=delivery_id,
                repository=data["repository"],
                branch=data["branch"],
                commit=data["commit"],
                message=data["message"],
                author=data["author"],
                files=data["files"],
            )
            await ApplyPushCommandHandler(uow, get_cipher()).handle(push)
        case "pull_request" if data["action"] == "closed":
            close = ClosePreviewsCommand(delivery_id, data["repository"], data["number"])
            await ClosePreviewsCommandHandler(uow).handle(close)
        case "pull_request":
            update = UpdatePreviewsCommand(
                delivery_id=delivery_id,
                repository=data["repository"],
                number=data["number"],
                base=data["base"],
                branch=data["branch"],
                commit=data["commit"],
                title=data["title"],
                author=data["author"],
            )
            await UpdatePreviewsCommandHandler(uow, get_providers(), get_cipher()).handle(update)
        case "installation":
            installation = Installation(
                id=InstallationID(data["installation_id"]),
                account=data["account"],
                suspended=data["action"] == "suspend",
            )
            command = ApplyInstallationCommand(delivery_id, data["action"], installation)
            await ApplyInstallationCommandHandler(uow).handle(command)
        case "repository":
            rename = RenameRepositoryCommand(delivery_id, data["old"], data["new"])
            await RenameRepositoryCommandHandler(uow).handle(rename)


@job("github.report")
async def report(ctx: JobContext) -> None:
    command = ReportDeploymentCommand(DeploymentID(UUID(ctx.payload["deployment_id"])))
    await ReportDeploymentCommandHandler(SAUnitOfWork(), get_github()).handle(command)


@periodic(15)
async def sweep() -> None:
    await SweepPreviewsCommandHandler(SAUnitOfWork()).handle(SweepPreviewsCommand())


@periodic(24 * 3600)
async def purge_events() -> None:
    await PurgeEventsCommandHandler(SAUnitOfWork()).handle(PurgeEventsCommand())
