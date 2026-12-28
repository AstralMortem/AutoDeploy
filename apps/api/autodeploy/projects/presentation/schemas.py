import re
from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, ValidationError, model_validator

from autodeploy.identity.core.domain.access import Level
from autodeploy.projects.core.application.commands import (
    CreateApplicationCommand,
    CreateEnvironmentCommand,
    CreateProjectCommand,
    ImportVariablesCommand,
    ReplaceVariablesCommand,
    SetPreviewsCommand,
    UpdateApplicationCommand,
    UpdateProjectCommand,
    VariableInput,
)
from autodeploy.projects.core.application.exceptions import InvalidSettings
from autodeploy.projects.core.application.queries import ApplicationResultDTO
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID, ProjectID
from autodeploy.projects.core.domain.value_objects import AppConfig as DomainAppConfig
from autodeploy.shared.core.domain.exceptions import DomainError
from autodeploy.shared.presentation.http.schemas import (
    GitRef,
    Name,
    RelativePath,
    Repository,
    Response,
    VariableName,
)

_IMAGE = re.compile(r"[a-z0-9][a-z0-9._/:-]*(:[A-Za-z0-9_][\w.-]{0,127})?(@sha256:[0-9a-f]{64})?")
# Names Docker gives the shared services in every environment network.
RESERVED = {"postgres", "redis", "rabbitmq", "mysql", "mongodb", "alloy", "traefik", "localhost"}


def _image(value: str) -> str:
    if not _IMAGE.fullmatch(value.strip()):
        raise ValueError("must be an image such as ghcr.io/owner/app:1.2")
    return value.strip()


def _not_reserved(value: str) -> str:
    if value in RESERVED:
        raise ValueError(f"{value} is reserved for a shared service")
    return value


AppName = Annotated[Name, AfterValidator(_not_reserved)]


def explain(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, e['loc']))}: {e['msg'].removeprefix('Value error, ')}" for e in error.errors()
    )


class Volume(BaseModel):
    name: Name
    path: str = Field(pattern=r"^/[^:\x00]+$", max_length=200)


class Job(BaseModel):
    name: Name
    command: str = Field(min_length=1, max_length=2000)
    schedule: str | None = Field(default=None, min_length=1, max_length=100)  # cron, in UTC
    timeout_minutes: int = Field(default=60, ge=1, le=1440)


class AppConfig(BaseModel):
    """The format of each field. How they depend on each other is up to the domain's AppConfig."""

    source: Literal["image", "github", "git"] = "image"
    image: Annotated[str, AfterValidator(_image), Field(max_length=300)] | None = None
    installation_id: int | None = None
    repository: Repository | None = None
    # Public repositories elsewhere. No credentials: they would end up in logs and API responses.
    git_url: str | None = Field(default=None, pattern=r"^https://[\w.-]+(:\d+)?/[\w./~-]+$", max_length=300)
    branch: GitRef | None = None
    auto_deploy: bool = True
    # Globs from the repository root. A push that changes none of them does not deploy.
    watch_paths: list[Annotated[str, Field(pattern=r"^[^/\s][^\x00\n]*$", max_length=200)]] = Field(
        default=[], max_length=50
    )
    build_strategy: Literal["dockerfile", "static"] = "dockerfile"
    build_context: RelativePath = "."
    dockerfile_path: RelativePath = "Dockerfile"  # relative to the build context
    build_command: str | None = Field(default=None, max_length=2000)  # static sites only
    static_output: RelativePath = "dist"

    start_command: str | None = Field(default=None, max_length=2000)
    port: int | None = Field(default=None, ge=1, le=65535)
    health_path: str | None = Field(default=None, pattern=r"^/\S*$", max_length=200)
    health_timeout: int = Field(default=60, ge=5, le=900)
    metrics_port: int | None = Field(default=None, ge=1, le=65535)
    metrics_path: str = Field(default="/metrics", pattern=r"^/\S*$", max_length=200)
    memory_mb: int = Field(default=512, ge=16, le=1_048_576)
    cpus: float = Field(default=1.0, ge=0.1, le=256)
    volumes: list[Volume] = Field(default=[], max_length=20)
    strategy: Literal["rolling", "recreate"] = "rolling"
    jobs: list[Job] = Field(default=[], max_length=20)


class AppCreate(AppConfig):
    name: AppName

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        try:
            self._config()
        except DomainError as error:
            raise ValueError(str(error)) from None
        return self

    def _config(self) -> DomainAppConfig:
        return DomainAppConfig.from_dict(self.model_dump())

    def to_dto(self, environment_id: UUID) -> CreateApplicationCommand:
        return CreateApplicationCommand(
            environment_id=EnvironmentID(environment_id), name=self.name, config=self._config()
        )


class AppChanges(AppConfig):
    """Any subset of the settings. Unknown and protected fields are ignored."""

    @classmethod
    def parse(cls, body: dict[str, Any]) -> Self:
        try:
            return cls.model_validate(body)
        except ValidationError as error:
            raise InvalidSettings(explain(error)) from None

    def to_dto(self, application_id: UUID) -> UpdateApplicationCommand:
        return UpdateApplicationCommand(
            application_id=ApplicationID(application_id), changes=self.model_dump(exclude_unset=True)
        )


class AppSummary(Response):
    id: UUID
    name: str
    runtime_status: str
    stopped: bool
    deleting: bool
    port: int | None


class EnvironmentRef(Response):
    id: UUID
    name: str
    project: ProjectRef


class ProjectRef(Response):
    id: UUID
    name: str


class AppOut(AppConfig, AppSummary):
    created_at: datetime
    environment: EnvironmentRef

    @classmethod
    def from_dto(cls, dto: ApplicationResultDTO) -> Self:
        return cls.model_validate(
            {
                **dto.config.to_dict(),
                **asdict(dto.summary),
                "created_at": dto.created_at,
                "environment": dto.environment,
            }
        )


class EnvironmentOut(Response):
    id: UUID
    name: str
    applications: list[AppSummary]
    previews_enabled: bool
    preview_of: UUID | None
    preview_repository: str | None
    preview_number: int | None
    expires_at: datetime | None


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)

    def to_create(self) -> CreateProjectCommand:
        return CreateProjectCommand(name=self.name, description=self.description)

    def to_update(self, project_id: UUID) -> UpdateProjectCommand:
        return UpdateProjectCommand(
            project_id=ProjectID(project_id), name=self.name, description=self.description
        )


class ProjectOut(Response):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)
    id: UUID
    created_at: datetime
    environments: list[EnvironmentOut]
    can_edit: bool = True  # whoever asks


class MemberIn(BaseModel):
    level: Level


class MemberOut(Response):
    user_id: UUID
    email: str
    level: Level


class EnvironmentIn(BaseModel):
    name: Name

    def to_dto(self, project_id: UUID) -> CreateEnvironmentCommand:
        return CreateEnvironmentCommand(project_id=ProjectID(project_id), name=self.name)


class EnvironmentUpdate(BaseModel):
    previews_enabled: bool

    def to_dto(self, environment_id: UUID) -> SetPreviewsCommand:
        return SetPreviewsCommand(environment_id=EnvironmentID(environment_id), enabled=self.previews_enabled)


class VariableIn(BaseModel):
    name: VariableName
    # None keeps the stored value: the API never returned it, so the client cannot send it back.
    value: str | None = Field(max_length=65536)
    is_secret: bool = True
    is_build: bool = False

    def to_input(self) -> VariableInput:
        return VariableInput(
            name=self.name, value=self.value, is_secret=self.is_secret, is_build=self.is_build
        )


def to_replace_variables(application_id: UUID, body: list[VariableIn]) -> ReplaceVariablesCommand:
    return ReplaceVariablesCommand(
        application_id=ApplicationID(application_id), variables=[item.to_input() for item in body]
    )


class VariableOut(Response):
    name: str
    value: str | None
    is_secret: bool
    is_build: bool


class VariableImport(BaseModel):
    text: str = Field(max_length=1_000_000)
    is_secret: bool = True

    def to_dto(self, application_id: UUID) -> ImportVariablesCommand:
        return ImportVariablesCommand(
            application_id=ApplicationID(application_id), text=self.text, is_secret=self.is_secret
        )
