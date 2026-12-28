from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from autodeploy.identity.core.domain.access import Level
from autodeploy.projects.core.domain.entities import Application, Environment, Project
from autodeploy.projects.core.domain.ids import ApplicationID, ProjectID
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class ListProjectsQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class GetProjectQuery(Query):
    project_id: ProjectID


@dataclass(slots=True, frozen=True)
class GetApplicationQuery(Query):
    application_id: ApplicationID


@dataclass(slots=True, frozen=True)
class GetContainerLogsQuery(Query):
    application_id: ApplicationID
    tail: int


@dataclass(slots=True, frozen=True)
class ListVariablesQuery(Query):
    application_id: ApplicationID


@dataclass(slots=True, frozen=True)
class ProjectRefDTO(QueryResultDTO):
    id: UUID
    name: str


@dataclass(slots=True, frozen=True)
class EnvironmentRefDTO(QueryResultDTO):
    id: UUID
    name: str
    project: ProjectRefDTO

    @classmethod
    def from_entity(cls, environment: Environment) -> EnvironmentRefDTO:
        project = environment.project
        return cls(
            id=environment.id.value,
            name=environment.name,
            project=ProjectRefDTO(id=project.id.value, name=project.name),
        )


@dataclass(slots=True, frozen=True)
class ApplicationSummaryDTO(QueryResultDTO):
    id: UUID
    name: str
    runtime_status: str
    stopped: bool
    deleting: bool
    port: int | None

    @classmethod
    def from_entity(cls, application: Application) -> ApplicationSummaryDTO:
        return cls(
            id=application.id.value,
            name=application.name,
            runtime_status=application.runtime_status.value,
            stopped=application.stopped,
            deleting=application.deleting,
            port=application.config.port,
        )


@dataclass(slots=True, frozen=True)
class ApplicationResultDTO(QueryResultDTO):
    summary: ApplicationSummaryDTO
    config: AppConfig
    created_at: datetime
    environment: EnvironmentRefDTO

    @classmethod
    def from_entity(cls, application: Application) -> ApplicationResultDTO:
        return cls(
            summary=ApplicationSummaryDTO.from_entity(application),
            config=application.config,
            created_at=application.created_at,
            environment=EnvironmentRefDTO.from_entity(application.environment),
        )


@dataclass(slots=True, frozen=True)
class EnvironmentResultDTO(QueryResultDTO):
    id: UUID
    name: str
    applications: list[ApplicationSummaryDTO]
    previews_enabled: bool
    preview_of: UUID | None
    preview_repository: str | None
    preview_number: int | None
    expires_at: datetime | None

    @classmethod
    def from_entity(cls, environment: Environment, applications: list[Application]) -> EnvironmentResultDTO:
        return cls(
            id=environment.id.value,
            name=environment.name,
            applications=[ApplicationSummaryDTO.from_entity(item) for item in applications],
            previews_enabled=environment.previews_enabled,
            preview_of=environment.preview_of.value if environment.preview_of else None,
            preview_repository=environment.preview_repository,
            preview_number=environment.preview_number,
            expires_at=environment.expires_at,
        )


@dataclass(slots=True, frozen=True)
class ProjectResultDTO(QueryResultDTO):
    id: UUID
    name: str
    description: str
    created_at: datetime
    environments: list[EnvironmentResultDTO]

    @classmethod
    def from_entity(cls, project: Project, environments: list[EnvironmentResultDTO]) -> ProjectResultDTO:
        return cls(
            id=project.id.value,
            name=project.name,
            description=project.description,
            created_at=project.created_at,
            environments=environments,
        )


@dataclass(slots=True, frozen=True)
class VariableResultDTO(QueryResultDTO):
    name: str
    value: str | None = field(repr=False)
    is_secret: bool
    is_build: bool


@dataclass(slots=True, frozen=True)
class ListMembersQuery(Query):
    project_id: ProjectID


@dataclass(slots=True, frozen=True)
class MemberDTO(QueryResultDTO):
    user_id: UUID
    email: str
    level: Level
