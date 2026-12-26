from dataclasses import dataclass, field
from datetime import datetime

from autodeploy.github.core.domain.entities import Installation, InstallationID, WebhookEvent
from autodeploy.projects.core.domain.ids import EnvironmentID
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
    installation_id: InstallationID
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
