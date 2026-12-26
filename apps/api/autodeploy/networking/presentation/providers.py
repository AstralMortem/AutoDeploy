from typing import Annotated

from autodeploy.networking.core.application.handlers.cloudflare import (
    ConnectCloudflareCommandHandler,
    DisconnectCloudflareCommandHandler,
    GetCloudflareStatusQueryHandler,
)
from autodeploy.networking.core.application.handlers.domains import (
    AddDomainCommandHandler,
    ListDomainsQueryHandler,
    RemoveDomainCommandHandler,
)
from autodeploy.networking.core.application.services import RouteSync
from autodeploy.networking.infrastructure.cloudflare import CloudflareDns
from autodeploy.networking.infrastructure.traefik import TraefikRoutes
from autodeploy.networking.infrastructure.verifier import HttpDomainVerifier
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork


def get_verifier() -> HttpDomainVerifier:
    return HttpDomainVerifier(get_config().secret_key.get_secret_value())


def get_routes() -> TraefikRoutes:
    return TraefikRoutes(get_config().traefik_dir)


def get_dns() -> CloudflareDns:
    return CloudflareDns(get_cipher())


def get_route_sync() -> RouteSync:
    """Worker only."""
    return RouteSync(SAUnitOfWork(), get_routes())


Verifier = Annotated[HttpDomainVerifier, provide(get_verifier)]
ListDomains = Annotated[ListDomainsQueryHandler, provide(lambda: ListDomainsQueryHandler(SAUnitOfWork()))]
AddDomain = Annotated[AddDomainCommandHandler, provide(lambda: AddDomainCommandHandler(SAUnitOfWork()))]
RemoveDomain = Annotated[
    RemoveDomainCommandHandler, provide(lambda: RemoveDomainCommandHandler(SAUnitOfWork()))
]
GetCloudflareStatus = Annotated[
    GetCloudflareStatusQueryHandler, provide(lambda: GetCloudflareStatusQueryHandler(SAUnitOfWork()))
]
ConnectCloudflare = Annotated[
    ConnectCloudflareCommandHandler,
    provide(lambda: ConnectCloudflareCommandHandler(SAUnitOfWork(), get_dns(), get_cipher())),
]
DisconnectCloudflare = Annotated[
    DisconnectCloudflareCommandHandler, provide(lambda: DisconnectCloudflareCommandHandler(SAUnitOfWork()))
]
