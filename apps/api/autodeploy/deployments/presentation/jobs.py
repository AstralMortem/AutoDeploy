"""Worker only."""

from uuid import UUID

from autodeploy.deployments.core.application.commands import (
    RunDeploymentCommand,
    RunJobCommand,
    ScheduleJobsCommand,
)
from autodeploy.deployments.core.application.handlers.jobs import (
    RunJobCommandHandler,
    ScheduleJobsCommandHandler,
)
from autodeploy.deployments.core.application.handlers.run import RunDeploymentCommandHandler, RunTools
from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.deployments.infrastructure.builder import BuildKitBuilder, BuildLimits
from autodeploy.deployments.infrastructure.probe import NetworkProbe
from autodeploy.github.presentation.providers import get_github
from autodeploy.networking.presentation.providers import get_route_sync
from autodeploy.resources.presentation.providers import get_providers
from autodeploy.runtime.presentation.worker_providers import get_engine, platform_containers
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.jobs import JobContext, job, periodic
from autodeploy.unit_of_work import SAUnitOfWork


def _tools() -> RunTools:
    config = get_config()
    limits = BuildLimits(
        memory_mb=config.build_memory_mb,
        cpus=config.build_cpus,
        cache=config.build_cache,
        timeout_minutes=config.build_timeout_minutes,
    )
    return RunTools(
        engine=get_engine(),
        platform=platform_containers(),
        builder=BuildKitBuilder(limits),
        tokens=get_github(),
        probe=NetworkProbe(),
        routes=get_route_sync(),
        providers=get_providers(),
        cipher=get_cipher(),
    )


@job("deployment.run")
async def run_deployment(ctx: JobContext) -> None:
    command = RunDeploymentCommand(
        deployment_id=DeploymentID(UUID(ctx.payload["deployment_id"])), job_id=ctx.id, attempt=ctx.attempt
    )
    await RunDeploymentCommandHandler(SAUnitOfWork, _tools()).handle(command)


@job("job.run")
async def run_job(ctx: JobContext) -> None:
    command = RunJobCommand(run_id=JobRunID(UUID(ctx.payload["run_id"])), job_id=ctx.id)
    await RunJobCommandHandler(SAUnitOfWork(), get_engine(), get_providers(), get_cipher()).handle(command)


@periodic(15)
async def schedule_jobs() -> None:
    await ScheduleJobsCommandHandler(SAUnitOfWork()).handle(ScheduleJobsCommand())
