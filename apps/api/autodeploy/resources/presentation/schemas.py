from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.projects.presentation.schemas import EnvironmentRef
from autodeploy.resources.core.application.commands import CreateLinkCommand, CreateResourceCommand
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.shared.presentation.http.schemas import Name, Response, VariableName


class ServiceStatus(Response):
    installed: bool = False
    healthy: bool = False
    error: str | None = Field(default=None, description="Why it is not healthy")


class ServicesStatus(Response):
    """Written by the worker, read by the API."""

    services: dict[str, ServiceStatus] = Field(
        description="By kind: postgres, redis, rabbitmq, mysql, mongodb"
    )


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
    variable: str = Field(description="Where the application finds the address", examples=["DATABASE_URL"])
    application: ResourceApp


class ResourceOut(Response):
    id: UUID
    name: str
    kind: str = Field(description="postgres, redis, rabbitmq, mysql or mongodb", examples=["postgres"])
    status: str = Field(description="provisioning, ready, failed or deleting", examples=["ready"])
    error: str | None = Field(description="Why it failed")
    usage: dict[str, Any] = Field(
        description="Size and connections, measured every minute. Fields depend on the kind"
    )
    created_at: datetime
    environment: EnvironmentRef
    links: list[ResourceUser] = Field(description="Applications that use it")


class LinkIn(BaseModel):
    resource_id: UUID
    variable: VariableName | None = Field(
        default=None,
        description="Null: DATABASE_URL, MONGODB_URL, REDIS_URL or CELERY_BROKER_URL, by kind",
        examples=["DATABASE_URL"],
    )
    scheme: str | None = Field(
        default=None,
        description="Start of the address, for libraries that want their driver in it. Null: the plain one",
        examples=["postgresql+asyncpg"],
    )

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
    variables: list[str] = Field(
        description="Names of all variables that it sets", examples=[["DATABASE_URL"]]
    )
