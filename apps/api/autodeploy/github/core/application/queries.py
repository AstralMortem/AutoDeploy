from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from autodeploy.github.core.domain.entities import Installation, InstallationID, WebhookEvent
from autodeploy.observability.core.application.queries import AlertRuleDTO, DashboardResultDTO
from autodeploy.projects.core.domain.ids import EnvironmentID
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class GetGitHubStatusQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class ListRepositoriesQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class ListBranchesQuery(Query):
    installation_id: InstallationID
    repository: str


@dataclass(slots=True, frozen=True)
class ListCommitsQuery(Query):
    installation_id: InstallationID
    repository: str
    branch: str


@dataclass(slots=True, frozen=True)
class ReadBlueprintQuery(Query):
    installation_id: InstallationID | None  # None: a public repository, read without a token
    repository: str
    branch: str


@dataclass(slots=True, frozen=True)
class GetEnvironmentContentQuery(Query):
    environment_id: EnvironmentID


@dataclass(slots=True, frozen=True)
class EnvironmentContentDTO(QueryResultDTO):
    services: list[str]
    applications: dict[str, set[str]]  # the names of their variables


@dataclass(slots=True, frozen=True)
class ExportEnvironmentQuery(Query):
    environment_id: EnvironmentID


@dataclass(slots=True, frozen=True)
class ExportedLink(QueryResultDTO):
    service: str
    variable: str
    scheme: str


@dataclass(slots=True, frozen=True)
class ExportedApplication(QueryResultDTO):
    name: str
    config: dict[str, Any]
    services: list[ExportedLink]
    variables: dict[str, str]
    secrets: list[str]  # only names
    build_variables: list[str]
    domains: list[str]


@dataclass(slots=True, frozen=True)
class ExportedEnvironmentDTO(QueryResultDTO):
    project: str
    environment: str
    services: dict[str, ResourceKind]
    applications: list[ExportedApplication]
    # Of the project, with $project- where its name was.
    dashboards: list[DashboardResultDTO]
    rules: list[AlertRuleDTO]


@dataclass(slots=True, frozen=True)
class InstallationDTO(QueryResultDTO):
    id: int
    account: str
    suspended: bool

    @classmethod
    def from_entity(cls, installation: Installation) -> InstallationDTO:
        return cls(id=installation.id.value, account=installation.account, suspended=installation.suspended)


@dataclass(slots=True, frozen=True)
class WebhookEventDTO(QueryResultDTO):
    delivery_id: str
    event: str
    repository: str | None
    result: str
    created_at: datetime

    @classmethod
    def from_entity(cls, event: WebhookEvent) -> WebhookEventDTO:
        return cls(
            delivery_id=event.id.value,
            event=event.event,
            repository=event.repository,
            result=event.result,
            created_at=event.created_at,
        )


@dataclass(slots=True, frozen=True)
class GitHubStatusDTO(QueryResultDTO):
    connected: bool
    name: str | None = None
    html_url: str | None = None
    install_url: str | None = None
    installations: list[InstallationDTO] = field(default_factory=list)
    events: list[WebhookEventDTO] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class RepositoryDTO(QueryResultDTO):
    installation_id: int
    full_name: str
    private: bool
    default_branch: str


@dataclass(slots=True, frozen=True)
class CommitDTO(QueryResultDTO):
    sha: str
    message: str
    author: str
    date: datetime
