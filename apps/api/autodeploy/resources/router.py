from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from autodeploy.core.crypto import decrypt
from autodeploy.core.db import Db, get_or_404
from autodeploy.identity.auth import current_user
from autodeploy.identity.settings import load
from autodeploy.projects.models import Environment
from autodeploy.projects.schemas import EnvironmentRef, Name, VariableName
from autodeploy.projects.service import get_application
from autodeploy.resources import service
from autodeploy.resources.models import Resource, ResourceLink
from autodeploy.resources.providers import PROVIDERS
from autodeploy.resources.status import ServicesStatus

router = APIRouter(tags=["resources"], dependencies=[Depends(current_user)])


class ResourceIn(BaseModel):
    name: Name
    kind: Literal["postgres", "redis", "rabbitmq"]


class ResourceApp(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class ResourceUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    variable: str
    application: ResourceApp


class ResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    kind: str
    status: str
    error: str | None
    usage: dict[str, Any]
    created_at: datetime
    environment: EnvironmentRef
    links: list[ResourceUser]


class LinkIn(BaseModel):
    resource_id: UUID
    variable: VariableName | None = None
    scheme: str | None = None


class LinkOut(BaseModel):
    id: UUID
    resource_id: UUID
    resource_name: str
    kind: str
    status: str
    variables: list[str]


def _link_out(row: ResourceLink) -> LinkOut:
    resource = row.resource
    names = PROVIDERS[resource.kind].variables(row.variable, row.scheme, resource.identifier, "")
    return LinkOut(
        id=row.id,
        resource_id=resource.id,
        resource_name=resource.name,
        kind=resource.kind,
        status=resource.status,
        variables=list(names),
    )


@router.get("/infrastructure/services", tags=["infrastructure"])
async def services(db: Db) -> ServicesStatus | None:
    return await load(db, "services", ServicesStatus)


@router.get("/resources")
async def list_resources(db: Db, environment_id: UUID | None = None) -> list[ResourceOut]:
    query = select(Resource).order_by(Resource.created_at)
    if environment_id:
        query = query.where(Resource.environment_id == environment_id)
    return [ResourceOut.model_validate(row) for row in await db.scalars(query)]


@router.post("/environments/{environment_id}/resources", status_code=202)
async def create_resource(environment_id: UUID, body: ResourceIn, db: Db) -> ResourceOut:
    environment = await get_or_404(db, Environment, environment_id)
    return ResourceOut.model_validate(await service.create_resource(db, environment, body.name, body.kind))


@router.post("/resources/{resource_id}/reveal")
async def reveal(resource_id: UUID, db: Db) -> dict[str, str]:
    """Connection details in plain text. A POST, so that it is audited."""
    resource = await get_or_404(db, Resource, resource_id)
    provider = PROVIDERS[resource.kind]
    password = decrypt(resource.password)
    return provider.variables(provider.variable, provider.schemes[0], resource.identifier, password)


@router.post("/resources/{resource_id}/rotate", status_code=202)
async def rotate(resource_id: UUID, db: Db) -> None:
    await service.rotate(db, await get_or_404(db, Resource, resource_id))


@router.delete("/resources/{resource_id}", status_code=202)
async def delete_resource(resource_id: UUID, db: Db) -> None:
    await service.delete_resource(db, await get_or_404(db, Resource, resource_id))


@router.get("/applications/{application_id}/links")
async def list_links(application_id: UUID, db: Db) -> list[LinkOut]:
    await get_application(db, application_id)
    rows = await db.scalars(select(ResourceLink).where(ResourceLink.application_id == application_id))
    return [_link_out(row) for row in rows]


@router.post("/applications/{application_id}/links", status_code=201)
async def create_link(application_id: UUID, body: LinkIn, db: Db) -> LinkOut:
    application = await get_application(db, application_id)
    resource = await get_or_404(db, Resource, body.resource_id)
    return _link_out(await service.link(db, application, resource, body.variable, body.scheme))


@router.delete("/links/{link_id}", status_code=204)
async def delete_link(link_id: UUID, db: Db) -> None:
    await db.delete(await get_or_404(db, ResourceLink, link_id))
