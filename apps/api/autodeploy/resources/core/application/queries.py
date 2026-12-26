from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from autodeploy.projects.core.application.queries import EnvironmentRefDTO
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.resources.core.domain.entities import Resource, ResourceLink
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class GetServicesQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class ListResourcesQuery(Query):
    environment_id: EnvironmentID | None


@dataclass(slots=True, frozen=True)
class RevealResourceQuery(Query):
    resource_id: ResourceID


@dataclass(slots=True, frozen=True)
class ListLinksQuery(Query):
    application_id: ApplicationID


@dataclass(slots=True, frozen=True)
class ResourceAppDTO(QueryResultDTO):
    id: UUID
    name: str


@dataclass(slots=True, frozen=True)
class ResourceUserDTO(QueryResultDTO):
    variable: str
    application: ResourceAppDTO

    @classmethod
    def from_entity(cls, link: ResourceLink) -> ResourceUserDTO:
        application = ResourceAppDTO(id=link.application.id.value, name=link.application.name)
        return cls(variable=link.variable, application=application)


@dataclass(slots=True, frozen=True)
class ResourceResultDTO(QueryResultDTO):
    id: UUID
    name: str
    kind: str
    status: str
    error: str | None
    usage: dict[str, Any]
    created_at: datetime
    environment: EnvironmentRefDTO
    links: list[ResourceUserDTO]

    @classmethod
    def from_entity(cls, resource: Resource) -> ResourceResultDTO:
        return cls(
            id=resource.id.value,
            name=resource.name,
            kind=resource.kind.value,
            status=resource.status.value,
            error=resource.error,
            usage=resource.usage,
            created_at=resource.created_at,
            environment=EnvironmentRefDTO.from_entity(resource.environment),
            links=[ResourceUserDTO.from_entity(link) for link in resource.links],
        )


@dataclass(slots=True, frozen=True)
class CredentialsDTO(QueryResultDTO):
    variables: dict[str, str] = field(repr=False)


@dataclass(slots=True, frozen=True)
class LinkResultDTO(QueryResultDTO):
    id: UUID
    resource_id: UUID
    resource_name: str
    kind: str
    status: str
    variables: list[str]

    @classmethod
    def from_entity(cls, link: ResourceLink, resource: Resource, variables: list[str]) -> LinkResultDTO:
        return cls(
            id=link.id.value,
            resource_id=resource.id.value,
            resource_name=resource.name,
            kind=resource.kind.value,
            status=resource.status.value,
            variables=variables,
        )
