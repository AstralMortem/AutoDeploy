import re
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# Names double as hostnames and container name parts.
Name = Annotated[str, Field(pattern=r"^[a-z]([a-z0-9-]{0,38}[a-z0-9])?$")]
VariableName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")]
_IMAGE = re.compile(r"[a-z0-9][a-z0-9._/:-]*(:[A-Za-z0-9_][\w.-]{0,127})?(@sha256:[0-9a-f]{64})?")
# Names Docker gives the shared services in every environment network.
RESERVED = {"postgres", "redis", "rabbitmq", "alloy", "traefik", "localhost"}


def _image(value: str) -> str:
    if not _IMAGE.fullmatch(value.strip()):
        raise ValueError("must be an image such as ghcr.io/owner/app:1.2")
    return value.strip()


def _not_reserved(value: str) -> str:
    if value in RESERVED:
        raise ValueError(f"{value} is reserved for a shared service")
    return value


Repository = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=200)]
# git reads a leading dash as an option.
GitRef = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_./+@#-]*$", max_length=250)]


RelativePath = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.@-][A-Za-z0-9_./@-]*$", max_length=200)]


class Volume(BaseModel):
    name: Name
    path: str = Field(pattern=r"^/[^:\x00]+$", max_length=200)


class AppConfig(BaseModel):
    """Everything a user can configure on an application."""

    model_config = ConfigDict(from_attributes=True)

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

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.source != "image" and self.build_strategy == "static":
            self.port = 80  # what the generated image listens on
        if self.health_path and not self.port:
            raise ValueError("a health check path needs a port")
        if self.volumes and self.strategy == "rolling":
            raise ValueError("applications with volumes must use the recreate strategy")
        required = {
            "image": ("image",),
            "github": ("installation_id", "repository", "branch"),
            "git": ("git_url", "branch"),
        }
        for field in required[self.source]:
            if not getattr(self, field):
                raise ValueError(f"{field.replace('_', ' ')} is required")
        for field in ("name", "path"):
            values = [getattr(volume, field) for volume in self.volumes]
            if len(set(values)) != len(values):
                raise ValueError(f"volume {field}s must be unique")
        return self


class AppCreate(AppConfig):
    name: Annotated[Name, AfterValidator(_not_reserved)]


class AppSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    runtime_status: str
    stopped: bool
    deleting: bool
    port: int | None


class EnvironmentRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    project: ProjectRef


class ProjectRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class AppOut(AppConfig, AppSummary):
    created_at: datetime
    environment: EnvironmentRef


class EnvironmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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


class ProjectOut(ProjectIn):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    environments: list[EnvironmentOut]


class EnvironmentIn(BaseModel):
    name: Name


class EnvironmentUpdate(BaseModel):
    previews_enabled: bool


class VariableIn(BaseModel):
    name: VariableName
    # None keeps the stored value: the API never returned it, so the client cannot send it back.
    value: str | None = Field(max_length=65536)
    is_secret: bool = True
    is_build: bool = False


class VariableOut(BaseModel):
    name: str
    value: str | None
    is_secret: bool
    is_build: bool


class VariableImport(BaseModel):
    text: str = Field(max_length=1_000_000)
    is_secret: bool = True
