"""Worker only."""

from uuid import UUID

from autodeploy.resources.core.application.commands import (
    CheckServicesCommand,
    MeasureUsageCommand,
    ProvisionResourceCommand,
    RemoveResourceCommand,
)
from autodeploy.resources.core.application.handlers.services import (
    CheckServicesCommandHandler,
    MeasureUsageCommandHandler,
    ProvisionResourceCommandHandler,
    RemoveResourceCommandHandler,
)
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.resources.presentation.providers import get_providers
from autodeploy.runtime.presentation.worker_providers import get_engine
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.jobs import JobContext, job, periodic
from autodeploy.unit_of_work import SAUnitOfWork


def _resource_id(ctx: JobContext) -> ResourceID:
    return ResourceID(UUID(ctx.payload["resource_id"]))


@job("resource.provision")
async def provision(ctx: JobContext) -> None:
    handler = ProvisionResourceCommandHandler(SAUnitOfWork(), get_providers(), get_cipher())
    await handler.handle(ProvisionResourceCommand(_resource_id(ctx)))


@job("resource.remove")
async def remove(ctx: JobContext) -> None:
    handler = RemoveResourceCommandHandler(SAUnitOfWork(), get_providers())
    await handler.handle(RemoveResourceCommand(_resource_id(ctx)))


@periodic(20)
async def check_services() -> None:
    handler = CheckServicesCommandHandler(SAUnitOfWork(), get_providers(), get_engine())
    await handler.handle(CheckServicesCommand())


@periodic(60)
async def measure_usage() -> None:
    handler = MeasureUsageCommandHandler(SAUnitOfWork(), get_providers())
    await handler.handle(MeasureUsageCommand())
