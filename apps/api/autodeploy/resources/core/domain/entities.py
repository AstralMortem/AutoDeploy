import secrets
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from autodeploy.projects.core.domain.entities import Application, Environment
from autodeploy.resources.core.domain.enums import ResourceKind, ResourceStatus
from autodeploy.resources.core.domain.exceptions import ResourceBusy, ResourceInUse, WrongEnvironment
from autodeploy.resources.core.domain.ids import ResourceID, ResourceLinkID
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity


@dataclass(slots=True, eq=False)
class ResourceLink(IDEntity[ResourceLinkID]):
    """An application uses a resource: its connection URL is injected as `variable`."""

    resource_id: ResourceID
    application: Application
    variable: str
    scheme: str


@dataclass(slots=True, eq=False)
class Resource(IDEntity[ResourceID]):
    """A database, Redis namespace or RabbitMQ vhost on one of the shared services."""

    environment: Environment
    name: str
    kind: ResourceKind
    password: str  # encrypted
    created_at: datetime
    status: ResourceStatus = ResourceStatus.PROVISIONING
    error: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    links: list[ResourceLink] = field(default_factory=list)

    @classmethod
    def create(cls, *, environment: Environment, name: str, kind: ResourceKind, password: str) -> Resource:
        return cls(
            id=ResourceID(),
            environment=environment,
            name=name,
            kind=kind,
            password=password,
            created_at=clock.now(),
        )

    @property
    def identifier(self) -> str:
        """Database, role, vhost, ACL user and key prefix all use this name."""
        return f"r_{self.id.value.hex[-12:]}"

    @property
    def users(self) -> set[Application]:
        return {link.application for link in self.links}

    def link_to(self, application: Application, *, variable: str, scheme: str) -> ResourceLink:
        self.ensure_linkable(application)
        link = ResourceLink(
            id=ResourceLinkID(),
            resource_id=self.id,
            application=application,
            variable=variable,
            scheme=scheme,
        )
        self.links.append(link)
        return link

    def ensure_linkable(self, application: Application) -> None:
        if self.environment != application.environment:
            raise WrongEnvironment("The resource belongs to another environment")
        if self.status is ResourceStatus.DELETING:
            raise ResourceBusy("The resource is being deleted")

    def rotate(self, password: str) -> None:
        if self.status not in (ResourceStatus.READY, ResourceStatus.FAILED):
            raise ResourceBusy(f"The resource is {self.status}")
        self.password, self.status = password, ResourceStatus.PROVISIONING

    def mark_deleting(self) -> None:
        if self.links:
            users = ", ".join(sorted({link.application.name for link in self.links}))
            raise ResourceInUse(f"Still used by {users}. Detach it there first")
        self.status = ResourceStatus.DELETING

    def mark_ready(self) -> None:
        self.status, self.error = ResourceStatus.READY, None

    def mark_failed(self, error: Exception) -> None:
        self.status, self.error = ResourceStatus.FAILED, f"{type(error).__name__}: {error}"[:1000]

    def measure(self, usage: dict[str, Any]) -> None:
        self.usage = usage


def new_password() -> str:
    """URL-safe on purpose: it goes into connection URLs and DDL unescaped."""
    return secrets.token_urlsafe(24)
