from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

from autodeploy.deployments.core.application.ports import IDeploymentsUnitOfWork
from autodeploy.projects.core.domain.repository import IEnvironmentRepository
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.repository import IResourceLinkRepository


class IResourcesUnitOfWork(IDeploymentsUnitOfWork, Protocol):
    @property
    def environments(self) -> IEnvironmentRepository: ...
    @property
    def resource_links(self) -> IResourceLinkRepository: ...


class IServiceProvider(Protocol):
    """One of the shared services. Every method is idempotent: jobs may run twice."""

    host: str  # name inside environment networks
    container: str
    variable: str  # default variable the URL is injected as
    schemes: tuple[str, ...]  # the first is the default

    async def provision(self, name: str, password: str) -> None:
        """Create the resource, or set its password when it exists."""
        ...

    async def remove(self, name: str) -> None: ...
    async def usage(self, name: str) -> dict[str, Any]: ...

    async def ping(self) -> None:
        """Raise when the service is not usable."""
        ...

    def variables(self, variable: str, scheme: str, name: str, password: str) -> dict[str, str]: ...


class IDatabase(IServiceProvider, Protocol):
    """A service whose content is part of backups."""

    async def dump(self, name: str, target: Path) -> None:
        """The file was read back afterwards."""
        ...

    async def restore(self, name: str, source: Path, old: Path) -> None:
        """The old content goes only after the new one was loaded without an error.
        `old` is from old_content(): a place to keep it in, for services that cannot rename a database."""
        ...

    async def fetch(self, url: str, target: Path) -> None:
        """Dump a database of another server."""
        ...

    async def load(self, name: str, password: str, source: Path, old: Path) -> None:
        """Like restore, for a dump of somebody else: with no more rights than the database's own user."""
        ...


type Databases = Mapping[ResourceKind, IDatabase]
type Providers = Mapping[ResourceKind, IServiceProvider]
