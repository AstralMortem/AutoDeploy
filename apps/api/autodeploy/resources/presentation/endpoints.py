from uuid import UUID

from fastapi import APIRouter, Depends

from autodeploy.identity.presentation.security import CurrentAccess, current_user
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.resources.core.application.commands import (
    DeleteLinkCommand,
    DeleteResourceCommand,
    RotateResourceCommand,
)
from autodeploy.resources.core.application.queries import (
    GetServicesQuery,
    ListLinksQuery,
    ListResourcesQuery,
    RevealResourceQuery,
)
from autodeploy.resources.core.domain.ids import ResourceID, ResourceLinkID
from autodeploy.resources.presentation import providers
from autodeploy.resources.presentation.schemas import LinkIn, LinkOut, ResourceIn, ResourceOut, ServicesStatus
from autodeploy.shared.presentation.http.openapi import errors

router = APIRouter(tags=["resources"], dependencies=[Depends(current_user)])


@router.get("/infrastructure/services", tags=["infrastructure"], summary="Shared services on this server")
async def services(handler: providers.GetServices) -> ServicesStatus | None:
    """Which of PostgreSQL, Redis, RabbitMQ, MySQL and MongoDB are installed and healthy. Null until the
    worker has run once."""
    status = await handler.handle(GetServicesQuery())
    return ServicesStatus.from_dto(status) if status else None


@router.get("/resources", summary="List databases, caches and queues")
async def list_resources(
    handler: providers.ListResources, access: CurrentAccess, environment_id: UUID | None = None
) -> list[ResourceOut]:
    """Of one environment, or of all projects that you see."""
    query = ListResourcesQuery(EnvironmentID(environment_id) if environment_id else None)
    found = await handler.handle(query)
    return [ResourceOut.from_dto(item) for item in found if access.sees(item.environment.project.id)]


@router.post(
    "/environments/{environment_id}/resources",
    status_code=202,
    summary="Create a database, cache or queue",
    responses=errors({409: "The name is taken, or the service is not installed"}),
)
async def create_resource(
    environment_id: UUID, body: ResourceIn, handler: providers.CreateResource
) -> ResourceOut:
    """In the background: `status` becomes `ready`. Link it to an application to hand over its address."""
    return ResourceOut.from_dto(await handler.handle(body.to_dto(environment_id)))


@router.post("/resources/{resource_id}/reveal", summary="Show connection details")
async def reveal(resource_id: UUID, handler: providers.RevealResource) -> dict[str, str]:
    """The variables with their password in plain text. A POST, so that it is audited. Needs the right to
    edit the project."""
    return (await handler.handle(RevealResourceQuery(ResourceID(resource_id)))).variables


@router.post(
    "/resources/{resource_id}/rotate",
    status_code=202,
    summary="Replace the password",
    responses=errors({409: "The resource is being created or deleted"}),
)
async def rotate(resource_id: UUID, handler: providers.RotateResource) -> None:
    """In the background. Running applications that use the resource are deployed again with the new one."""
    await handler.handle(RotateResourceCommand(ResourceID(resource_id)))


@router.delete(
    "/resources/{resource_id}",
    status_code=202,
    summary="Delete a resource",
    responses=errors({409: "An application still uses it"}),
)
async def delete_resource(resource_id: UUID, handler: providers.DeleteResource) -> None:
    """In the background, with its data. This cannot be undone."""
    await handler.handle(DeleteResourceCommand(ResourceID(resource_id)))


@router.get("/applications/{application_id}/links", summary="List the resources of an application")
async def list_links(application_id: UUID, handler: providers.ListLinks) -> list[LinkOut]:
    """With the names of the variables that each one sets."""
    links = await handler.handle(ListLinksQuery(ApplicationID(application_id)))
    return [LinkOut.from_dto(link) for link in links]


@router.post(
    "/applications/{application_id}/links",
    status_code=201,
    summary="Give an application a resource",
    responses=errors(
        {
            400: "The `scheme` is unknown, or it is in another environment",
            409: "Another resource sets that variable, or this one is being deleted",
        }
    ),
)
async def create_link(application_id: UUID, body: LinkIn, handler: providers.CreateLink) -> LinkOut:
    """Its address is set as a variable from the next deployment on. Both have to be in the same
    environment."""
    return LinkOut.from_dto(await handler.handle(body.to_dto(application_id)))


@router.delete("/links/{link_id}", status_code=204, summary="Take a resource from an application")
async def delete_link(link_id: UUID, handler: providers.DeleteLink) -> None:
    """The variables are gone from the next deployment on. The data stays."""
    await handler.handle(DeleteLinkCommand(ResourceLinkID(link_id)))
