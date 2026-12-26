from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.networking.core.application.commands import (
    ReconcileRoutesCommand,
    SyncPlatformRoutesCommand,
)
from autodeploy.networking.core.application.ports import IDomainVerifier, INetworkingUnitOfWork, IRoutes
from autodeploy.networking.core.application.services import RouteSync, route_owner
from autodeploy.networking.core.domain.settings import DomainStatus
from autodeploy.shared.core.application.handlers import CommandHandler
from autodeploy.shared.core.application.ports.uow import IUnitOfWork

PLATFORM = "platform"
GRAFANA = "grafana"
GRAFANA_URL = "http://obs-grafana:3000"


class ReconcileRoutesCommandHandler(CommandHandler[ReconcileRoutesCommand, None]):
    """Rewrites every route, and drops those of applications that no longer exist."""

    def __init__(self, uow: INetworkingUnitOfWork, routes: IRoutes, sync: RouteSync) -> None:
        self._uow = uow
        self._routes = routes
        self._sync = sync

    async def handle(self, cmd: ReconcileRoutesCommand) -> None:
        async with self._uow:
            applications = await self._uow.applications.list_all()
        for application in applications:
            await self._sync.sync(application.id)
        self._routes.keep_only({PLATFORM, GRAFANA, *(route_owner(item.id) for item in applications)})


class SyncPlatformRoutesCommandHandler(CommandHandler[SyncPlatformRoutesCommand, None]):
    """The panel keeps answering on the server's IP until its domain is proven to work."""

    def __init__(
        self, uow: IUnitOfWork, routes: IRoutes, verifier: IDomainVerifier, grafana_domain: str
    ) -> None:
        self._uow = uow
        self._routes = routes
        self._verifier = verifier
        self._grafana_domain = grafana_domain

    async def handle(self, cmd: SyncPlatformRoutesCommand) -> None:
        async with self._uow:
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
        domain, grafana = settings.platform_domain, self._grafana_domain
        self._routes.publish_platform(
            domain, domain is not None and await self._is_verified(PLATFORM, domain, settings)
        )
        if grafana and await self._is_verified(GRAFANA, grafana, settings):
            self._routes.publish(GRAFANA, [(grafana, True)], GRAFANA_URL)
        else:
            self._routes.remove(GRAFANA)

    async def _is_verified(self, owner: str, domain: str, settings: PlatformSettings) -> bool:
        """Checked until it succeeds once; the result is kept per domain."""
        key = DomainStatus.key_for(owner)
        async with self._uow:
            status = await self._uow.settings.get(DomainStatus, key)
        if status and status.domain == domain and not status.message:
            return True
        message = await self._verifier.check(domain, settings.server_ip)
        async with self._uow:
            await self._uow.settings.put(DomainStatus(domain=domain, message=message), key)
            await self._uow.commit()
        return not message
