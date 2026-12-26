"""Worker only: it owns the routes."""

from uuid import UUID

from autodeploy.networking.core.application.commands import (
    CleanUpDomainCommand,
    ReconcileRoutesCommand,
    SetUpDomainCommand,
    SyncPlatformRoutesCommand,
    VerifyPendingDomainsCommand,
)
from autodeploy.networking.core.application.handlers.domains import (
    CleanUpDomainCommandHandler,
    SetUpDomainCommandHandler,
    VerifyPendingDomainsCommandHandler,
)
from autodeploy.networking.core.application.handlers.routes import (
    GLITCHTIP,
    GRAFANA,
    ReconcileRoutesCommandHandler,
    SyncPlatformRoutesCommandHandler,
)
from autodeploy.networking.core.domain.entities import DnsRecord
from autodeploy.networking.core.domain.ids import DomainID
from autodeploy.networking.presentation.providers import get_dns, get_route_sync, get_routes, get_verifier
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.jobs import JobContext, job, periodic
from autodeploy.unit_of_work import SAUnitOfWork


@job("domain.setup")
async def setup(ctx: JobContext) -> None:
    handler = SetUpDomainCommandHandler(SAUnitOfWork(), get_verifier(), get_route_sync(), get_dns())
    await handler.handle(SetUpDomainCommand(DomainID(UUID(ctx.payload["domain_id"]))))


@job("domain.cleanup")
async def cleanup(ctx: JobContext) -> None:
    zone, record = ctx.payload["zone"], ctx.payload["record"]
    handler = CleanUpDomainCommandHandler(SAUnitOfWork(), get_route_sync(), get_dns())
    await handler.handle(
        CleanUpDomainCommand(
            application_id=ApplicationID(UUID(ctx.payload["application_id"])),
            record=DnsRecord(zone=zone, id=record) if record else None,
        )
    )


@periodic(60)
async def verify_pending() -> None:
    handler = VerifyPendingDomainsCommandHandler(SAUnitOfWork(), get_verifier(), get_route_sync())
    await handler.handle(VerifyPendingDomainsCommand())


@periodic(60)
async def reconcile_routes() -> None:
    handler = ReconcileRoutesCommandHandler(SAUnitOfWork(), get_routes(), get_route_sync())
    await handler.handle(ReconcileRoutesCommand())


@periodic(10)
async def sync_platform_routes() -> None:
    config = get_config()
    hosts = {GRAFANA: config.grafana_domain, GLITCHTIP: config.glitchtip_host}
    handler = SyncPlatformRoutesCommandHandler(SAUnitOfWork(), get_routes(), get_verifier(), hosts)
    await handler.handle(SyncPlatformRoutesCommand())
