"""Worker only."""

from typing import Any
from uuid import UUID

from autodeploy.projects.core.domain.enums import ControlAction
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.runtime.core.application.commands import (
    ControlContainersCommand,
    ReconcileNetworksCommand,
    RemoveApplicationCommand,
    RemoveNetworkCommand,
    ReportRuntimeCommand,
    ReportServerCommand,
)
from autodeploy.runtime.core.application.handlers.containers import (
    ControlContainersCommandHandler,
    ReadContainerLogsQueryHandler,
    ReconcileNetworksCommandHandler,
    RemoveApplicationCommandHandler,
    RemoveNetworkCommandHandler,
    ReportRuntimeCommandHandler,
)
from autodeploy.runtime.core.application.handlers.server import ReportServerCommandHandler
from autodeploy.runtime.core.application.queries import ReadContainerLogsQuery
from autodeploy.runtime.infrastructure.server import HostMonitor
from autodeploy.runtime.presentation.worker_providers import get_engine, platform_containers
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.jobs import JobContext, job, periodic
from autodeploy.unit_of_work import SAUnitOfWork


def _application_id(ctx: JobContext) -> ApplicationID:
    return ApplicationID(UUID(ctx.payload["application_id"]))


@job("application.control")
async def control(ctx: JobContext) -> None:
    command = ControlContainersCommand(_application_id(ctx), ControlAction(ctx.payload["action"]))
    await ControlContainersCommandHandler(get_engine()).handle(command)
    await report_runtime()


@job("application.logs")
async def logs(ctx: JobContext) -> dict[str, Any]:
    query = ReadContainerLogsQuery(_application_id(ctx), ctx.payload["tail"])
    return {"lines": await ReadContainerLogsQueryHandler(get_engine()).handle(query)}


@job("application.delete")
async def delete(ctx: JobContext) -> None:
    command = RemoveApplicationCommand(_application_id(ctx), ctx.payload["delete_volumes"])
    await RemoveApplicationCommandHandler(SAUnitOfWork(), get_engine()).handle(command)


@job("environment.cleanup")
async def cleanup_environment(ctx: JobContext) -> None:
    await RemoveNetworkCommandHandler(get_engine()).handle(RemoveNetworkCommand(ctx.payload["network"]))


@periodic(30)
async def reconcile_networks() -> None:
    handler = ReconcileNetworksCommandHandler(SAUnitOfWork(), get_engine(), platform_containers())
    await handler.handle(ReconcileNetworksCommand())


@periodic(15)
async def report_runtime() -> None:
    await ReportRuntimeCommandHandler(SAUnitOfWork(), get_engine()).handle(ReportRuntimeCommand())


@periodic(15)
async def report_status() -> None:
    # A named volume lives on the Docker data disk, which is the one that fills up.
    handler = ReportServerCommandHandler(SAUnitOfWork(), HostMonitor(get_config().traefik_dir))
    await handler.handle(ReportServerCommand())
