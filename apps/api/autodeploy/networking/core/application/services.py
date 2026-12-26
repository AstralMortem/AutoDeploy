"""Steps that several use cases share. The functions run in the caller's transaction and never commit."""

from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.networking.core.application.exceptions import DomainTaken, NoAppsDomain, NoPort
from autodeploy.networking.core.application.ports import IDomainsUnitOfWork, INetworkingUnitOfWork, IRoutes
from autodeploy.networking.core.domain.entities import MAX_LABEL, Domain, unique_label
from autodeploy.projects.core.domain.entities import Application
from autodeploy.projects.core.domain.ids import ApplicationID


async def add_domain(
    uow: IDomainsUnitOfWork, application: Application, hostname: str | None, https: bool
) -> Domain:
    """Without a hostname, generate one under the applications domain."""
    if application.config.port is None:
        raise NoPort("This application has no port to route to")
    settings = await uow.settings.get(PlatformSettings) or PlatformSettings()
    if hostname is None:
        if not settings.apps_domain:
            raise NoAppsDomain("Set the applications domain in Settings first")
        hostname = await _generate(uow, application, settings.apps_domain)
    if hostname == settings.platform_domain:
        raise DomainTaken("The panel uses this domain")
    if await uow.domains.is_taken(hostname):
        raise DomainTaken(f"{hostname} is already in use")
    domain = Domain.create(application_id=application.id, hostname=hostname, https=https)
    await uow.domains.add(domain)
    await uow.jobs.enqueue(
        "domain.setup", {"domain_id": str(domain.id)}, key=f"domain:{domain.id}", max_attempts=3
    )
    return domain


async def _generate(uow: IDomainsUnitOfWork, application: Application, suffix: str) -> str:
    label = f"{application.name}-{application.environment.name}"
    if len(label) > MAX_LABEL or await uow.domains.is_taken(f"{label}.{suffix}"):
        label = unique_label(label)
    return f"{label}.{suffix}"


async def remove_domain(uow: IDomainsUnitOfWork, domain: Domain) -> None:
    await uow.domains.delete(domain)
    payload = {
        "application_id": str(domain.application_id),
        "zone": domain.record.zone if domain.record else None,
        "record": domain.record.id if domain.record else None,
    }
    await uow.jobs.enqueue("domain.cleanup", payload, max_attempts=3)


def route_owner(application_id: ApplicationID) -> str:
    return f"app-{application_id.value.hex}"


class RouteSync:
    """Points an application's domains at its live container. Worker only: it owns the routes."""

    def __init__(self, uow: INetworkingUnitOfWork, routes: IRoutes) -> None:
        self._uow = uow
        self._routes = routes

    async def sync(self, application_id: ApplicationID) -> bool:
        """True when the application has any route."""
        async with self._uow:
            live = await self._uow.deployments.get_active(application_id)
            domains = await self._uow.domains.list_for(application_id)
        owner = route_owner(application_id)
        if live is None or live.config.port is None or not domains:
            self._routes.remove(owner)
            return False
        hosts = [(domain.hostname, domain.https and domain.verified) for domain in domains]
        self._routes.publish(owner, hosts, f"http://{live.container}:{live.config.port}")
        return True
