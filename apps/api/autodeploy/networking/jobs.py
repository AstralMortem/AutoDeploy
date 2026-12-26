"""Worker only: owns the Traefik files."""

from uuid import UUID

import structlog
from pydantic import BaseModel
from sqlalchemy import select

from autodeploy.core.db import session_scope
from autodeploy.core.errors import AppError
from autodeploy.core.jobs import JobContext, job, periodic
from autodeploy.deployments.models import Deployment
from autodeploy.identity.settings import PlatformSettings, load, load_settings, save
from autodeploy.networking import cloudflare, traefik, verify
from autodeploy.networking.cloudflare import Cloudflare
from autodeploy.networking.models import Domain
from autodeploy.projects.models import Application

log = structlog.get_logger("autodeploy.networking")


class PlatformDomainStatus(BaseModel):
    domain: str
    message: str  # empty: verified


async def sync_routes(application_id: UUID) -> bool:
    """Point the application's domains at its live container. True when it has any route."""
    async with session_scope() as session:
        live = await session.scalar(
            select(Deployment).where(
                Deployment.application_id == application_id, Deployment.status == "active"
            )
        )
        domains = (
            await session.scalars(
                select(Domain).where(Domain.application_id == application_id).order_by(Domain.created_at)
            )
        ).all()
    name = f"app-{application_id.hex}"
    port = live.config["port"] if live else None
    if live is None or port is None or not domains:
        traefik.remove_file(name)
        return False
    hosts = [(domain.hostname, domain.https and domain.verified) for domain in domains]
    traefik.write_file(name, traefik.http_routes(name, hosts, f"http://{live.container}:{port}"))
    return True


async def _verify(domain: Domain, settings: PlatformSettings) -> None:
    problem = await verify.check(domain.hostname, str(settings.server_ip) if settings.server_ip else None)
    async with session_scope() as session:
        row = await session.get(Domain, domain.id)
        if row is None:
            return
        row.verified, row.message = not problem, problem or None
    if not problem:
        await sync_routes(domain.application_id)


@job("domain.setup")
async def setup(ctx: JobContext) -> None:
    async with session_scope() as session:
        domain = await session.get(Domain, UUID(ctx.payload["domain_id"]))
        settings = await load_settings(session)
        account = await load(session, "cloudflare", Cloudflare)
    if domain is None:
        return
    await sync_routes(domain.application_id)  # plain HTTP right away, which verification needs
    if account and settings.server_ip and domain.cloudflare_record is None:
        try:
            created = await cloudflare.create_record(account, domain.hostname, str(settings.server_ip))
        except AppError as error:
            async with session_scope() as session:
                if row := await session.get(Domain, domain.id):
                    row.message = str(error)
            return
        if created:
            async with session_scope() as session:
                if row := await session.get(Domain, domain.id):
                    row.cloudflare_zone, row.cloudflare_record = created
    await _verify(domain, settings)


@job("domain.cleanup")
async def cleanup(ctx: JobContext) -> None:
    await sync_routes(UUID(ctx.payload["application_id"]))
    async with session_scope() as session:
        account = await load(session, "cloudflare", Cloudflare)
    if account and ctx.payload["record"]:
        await cloudflare.delete_record(account, ctx.payload["zone"], ctx.payload["record"])


@periodic(60)
async def verify_pending() -> None:
    async with session_scope() as session:
        settings = await load_settings(session)
        pending = (await session.scalars(select(Domain).where(~Domain.verified))).all()
    for domain in pending:
        await _verify(domain, settings)


@periodic(60)
async def reconcile_routes() -> None:
    """Rewrite every route, and drop files of applications that no longer exist."""
    async with session_scope() as session:
        applications = (await session.scalars(select(Application.id))).all()
    for application_id in applications:
        await sync_routes(application_id)
    traefik.keep_only({"platform", *(f"app-{key.hex}" for key in applications)})


@periodic(10)
async def sync_platform_route() -> None:
    """The panel keeps answering on the server's IP until its domain is proven to work."""
    async with session_scope() as session:
        settings = await load_settings(session)
        status = await load(session, "platform_domain_status", PlatformDomainStatus)
    domain = settings.platform_domain
    verified = status is not None and status.domain == domain and not status.message
    traefik.write_platform(domain, verified)
    if domain and not verified:
        address = str(settings.server_ip) if settings.server_ip else None
        message = await verify.check(domain, address)
        async with session_scope() as session:
            await save(
                session, "platform_domain_status", PlatformDomainStatus(domain=domain, message=message)
            )
