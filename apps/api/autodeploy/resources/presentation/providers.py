from typing import Annotated

from autodeploy.resources.core.application.handlers.links import (
    CreateLinkCommandHandler,
    DeleteLinkCommandHandler,
    ListLinksQueryHandler,
)
from autodeploy.resources.core.application.handlers.resources import (
    CreateResourceCommandHandler,
    DeleteResourceCommandHandler,
    ListResourcesQueryHandler,
    RevealResourceQueryHandler,
    RotateResourceCommandHandler,
)
from autodeploy.resources.core.application.handlers.services import GetServicesQueryHandler
from autodeploy.resources.infrastructure.providers import get_databases, get_providers
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork

__all__ = ["get_databases", "get_providers"]  # for the modules that act on the shared services

GetServices = Annotated[GetServicesQueryHandler, provide(lambda: GetServicesQueryHandler(SAUnitOfWork()))]
ListResources = Annotated[
    ListResourcesQueryHandler, provide(lambda: ListResourcesQueryHandler(SAUnitOfWork()))
]
CreateResource = Annotated[
    CreateResourceCommandHandler,
    provide(lambda: CreateResourceCommandHandler(SAUnitOfWork(), get_cipher())),
]
RevealResource = Annotated[
    RevealResourceQueryHandler,
    provide(lambda: RevealResourceQueryHandler(SAUnitOfWork(), get_providers(), get_cipher())),
]
RotateResource = Annotated[
    RotateResourceCommandHandler,
    provide(lambda: RotateResourceCommandHandler(SAUnitOfWork(), get_cipher())),
]
DeleteResource = Annotated[
    DeleteResourceCommandHandler, provide(lambda: DeleteResourceCommandHandler(SAUnitOfWork()))
]
ListLinks = Annotated[
    ListLinksQueryHandler, provide(lambda: ListLinksQueryHandler(SAUnitOfWork(), get_providers()))
]
CreateLink = Annotated[
    CreateLinkCommandHandler, provide(lambda: CreateLinkCommandHandler(SAUnitOfWork(), get_providers()))
]
DeleteLink = Annotated[DeleteLinkCommandHandler, provide(lambda: DeleteLinkCommandHandler(SAUnitOfWork()))]
