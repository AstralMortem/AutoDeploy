import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.errors import AppError, ConflictError
from autodeploy.core.jobs import enqueue
from autodeploy.identity.settings import load_settings
from autodeploy.networking.models import Domain
from autodeploy.projects.models import Application


async def add_domain(
    session: AsyncSession, application: Application, hostname: str | None, https: bool
) -> Domain:
    """Without a hostname, generate one under the applications domain."""
    if application.port is None:
        raise AppError("This application has no port to route to")
    settings = await load_settings(session)
    if hostname is None:
        if not settings.apps_domain:
            raise ConflictError("Set the applications domain in Settings first")
        hostname = await _generate(session, application, settings.apps_domain)
    if hostname == settings.platform_domain:
        raise ConflictError("The panel uses this domain")
    if await _taken(session, hostname):
        raise ConflictError(f"{hostname} is already in use")
    domain = Domain(application=application, hostname=hostname, https=https)
    session.add(domain)
    await session.flush()
    await enqueue(
        session, "domain.setup", {"domain_id": str(domain.id)}, key=f"domain:{domain.id}", max_attempts=3
    )
    return domain


async def _taken(session: AsyncSession, hostname: str) -> bool:
    return await session.scalar(select(Domain.id).where(Domain.hostname == hostname)) is not None


async def _generate(session: AsyncSession, application: Application, suffix: str) -> str:
    label = f"{application.name}-{application.environment.name}"
    if len(label) > 63 or await _taken(session, f"{label}.{suffix}"):
        label = f"{label[:56].rstrip('-')}-{secrets.token_hex(3)}"
    return f"{label}.{suffix}"


async def remove_domain(session: AsyncSession, domain: Domain) -> None:
    payload = {
        "application_id": str(domain.application_id),
        "zone": domain.cloudflare_zone,
        "record": domain.cloudflare_record,
    }
    await session.delete(domain)
    await enqueue(session, "domain.cleanup", payload, max_attempts=3)
