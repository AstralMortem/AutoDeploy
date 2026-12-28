from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.projects.presentation.schemas import EnvironmentRef
from autodeploy.resources.core.application.commands import CreateLinkCommand, CreateResourceCommand
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.shared.presentation.http.schemas import Name, Response, VariableName


class ServiceStatus(Response):
    installed: bool = False
    healthy: bool = False
    error: str | None = None


class ServicesStatus(Response):
    """Written by the worker, read by the API."""

    services: dict[str, ServiceStatus]


class ResourceIn(BaseModel):
    name: Name
    kind: Literal["postgres", "redis", "rabbitmq", "mysql", "mongodb"]

    def to_dto(self, environment_id: UUID) -> CreateResourceCommand:
        return CreateResourceCommand(
            environment_id=EnvironmentID(environment_id), name=self.name, kind=ResourceKind(self.kind)
        )


class ResourceApp(Response):
    id: UUID
    name: str


class ResourceUser(Response):
    variable: str
    application: ResourceApp


class ResourceOut(Response):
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

    def to_dto(self, application_id: UUID) -> CreateLinkCommand:
        return CreateLinkCommand(
            application_id=ApplicationID(application_id),
            resource_id=ResourceID(self.resource_id),
            variable=self.variable,
            scheme=self.scheme,
        )


class LinkOut(Response):
    id: UUID
    resource_id: UUID
    resource_name: str
    kind: str
    status: str
    variables: list[str]
