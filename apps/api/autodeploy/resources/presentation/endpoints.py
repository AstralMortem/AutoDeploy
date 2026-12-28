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

router = APIRouter(tags=["resources"], dependencies=[Depends(current_user)])


@router.get("/infrastructure/services", tags=["infrastructure"])
async def services(handler: providers.GetServices) -> ServicesStatus | None:
    status = await handler.handle(GetServicesQuery())
    return ServicesStatus.from_dto(status) if status else None


@router.get("/resources")
async def list_resources(
    handler: providers.ListResources, access: CurrentAccess, environment_id: UUID | None = None
) -> list[ResourceOut]:
    query = ListResourcesQuery(EnvironmentID(environment_id) if environment_id else None)
    found = await handler.handle(query)
    return [ResourceOut.from_dto(item) for item in found if access.sees(item.environment.project.id)]


@router.post("/environments/{environment_id}/resources", status_code=202)
async def create_resource(
    environment_id: UUID, body: ResourceIn, handler: providers.CreateResource
) -> ResourceOut:
    return ResourceOut.from_dto(await handler.handle(body.to_dto(environment_id)))


@router.post("/resources/{resource_id}/reveal")
async def reveal(resource_id: UUID, handler: providers.RevealResource) -> dict[str, str]:
    """Connection details in plain text. A POST, so that it is audited."""
    return (await handler.handle(RevealResourceQuery(ResourceID(resource_id)))).variables


@router.post("/resources/{resource_id}/rotate", status_code=202)
async def rotate(resource_id: UUID, handler: providers.RotateResource) -> None:
    await handler.handle(RotateResourceCommand(ResourceID(resource_id)))


@router.delete("/resources/{resource_id}", status_code=202)
async def delete_resource(resource_id: UUID, handler: providers.DeleteResource) -> None:
    await handler.handle(DeleteResourceCommand(ResourceID(resource_id)))


@router.get("/applications/{application_id}/links")
async def list_links(application_id: UUID, handler: providers.ListLinks) -> list[LinkOut]:
    links = await handler.handle(ListLinksQuery(ApplicationID(application_id)))
    return [LinkOut.from_dto(link) for link in links]


@router.post("/applications/{application_id}/links", status_code=201)
async def create_link(application_id: UUID, body: LinkIn, handler: providers.CreateLink) -> LinkOut:
    return LinkOut.from_dto(await handler.handle(body.to_dto(application_id)))


@router.delete("/links/{link_id}", status_code=204)
async def delete_link(link_id: UUID, handler: providers.DeleteLink) -> None:
    await handler.handle(DeleteLinkCommand(ResourceLinkID(link_id)))
