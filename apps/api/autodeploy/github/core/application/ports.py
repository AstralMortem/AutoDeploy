from dataclasses import dataclass, field
from typing import Protocol

from autodeploy.github.core.application.queries import CommitDTO, RepositoryDTO
from autodeploy.github.core.domain.entities import Installation
from autodeploy.github.core.domain.repository import IInstallationRepository, IWebhookEventRepository
from autodeploy.observability.core.application.ports import IObservabilityUnitOfWork
from autodeploy.projects.core.application.ports import IProjectsUnitOfWork
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork


class IGitHubUnitOfWork(IProjectsUnitOfWork, IResourcesUnitOfWork, IObservabilityUnitOfWork, Protocol):
    @property
    def installations(self) -> IInstallationRepository: ...
    @property
    def webhook_events(self) -> IWebhookEventRepository: ...


@dataclass(slots=True, frozen=True)
class AppRegistration:
    id: int
    slug: str
    name: str
    html_url: str
    private_key: str = field(repr=False)
    webhook_secret: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class GitHubRepository:
    """A repository, and the installation that gives access to it."""

    installation_id: int
    name: str


@dataclass(slots=True, frozen=True)
class DeploymentReport:
    state: str
    description: str
    environment_url: str | None
    log_url: str | None


@dataclass(slots=True, frozen=True)
class CheckReport:
    name: str
    sha: str
    conclusion: str | None  # None: still running
    title: str
    summary: str
    details_url: str | None


class IGitHubClient(Protocol):
    async def convert_manifest(self, code: str) -> AppRegistration: ...
    async def installations(self) -> list[Installation]: ...
    async def repositories(self, installation_id: int) -> list[RepositoryDTO]: ...
    async def branches(self, repository: GitHubRepository) -> list[str]: ...
    async def commits(self, repository: GitHubRepository, branch: str) -> list[CommitDTO]: ...

    async def read_public_file(self, repository: str, path: str, branch: str) -> bytes | None: ...
    async def read_file(self, repository: GitHubRepository, path: str, branch: str) -> bytes | None:
        """None when there is no such file, or no such branch."""
        ...

    async def create_deployment(
        self, repository: GitHubRepository, *, sha: str, environment: str, production: bool
    ) -> int: ...

    async def report_deployment(
        self, repository: GitHubRepository, deployment_id: int, report: DeploymentReport
    ) -> None: ...

    async def create_check(self, repository: GitHubRepository, report: CheckReport) -> int: ...
    async def update_check(
        self, repository: GitHubRepository, check_id: int, report: CheckReport
    ) -> None: ...
