import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from autodeploy.projects.core.domain.enums import RuntimeStatus
from autodeploy.projects.core.domain.exceptions import VariableNeedsValue
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID, ProjectID, VariableID
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity

PRODUCTION = "production"


@dataclass(slots=True, eq=False)
class Project(IDEntity[ProjectID]):
    name: str
    description: str
    created_at: datetime

    @classmethod
    def create(cls, *, name: str, description: str) -> Project:
        return cls(id=ProjectID(), name=name, description=description, created_at=clock.now())

    def describe(self, *, name: str, description: str) -> None:
        self.name, self.description = name, description

    @property
    def service_prefix(self) -> str:
        """In front of the names of its applications in telemetry, where all projects share one namespace."""
        slug = re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")
        return f"{slug}-" if slug else ""


@dataclass(slots=True, eq=False)
class Environment(IDEntity[EnvironmentID]):
    project: Project
    name: str
    created_at: datetime
    # Pull requests get a copy of this environment. At most one per project.
    previews_enabled: bool = False
    # Set on such a copy.
    preview_of: EnvironmentID | None = None
    preview_repository: str | None = None
    preview_number: int | None = None
    expires_at: datetime | None = None  # in the past: being deleted

    @classmethod
    def create(cls, *, project: Project, name: str) -> Environment:
        return cls(id=EnvironmentID(), project=project, name=name, created_at=clock.now())

    @property
    def network(self) -> str:
        return f"ad-env-{self.id.value.hex[-12:]}"

    @property
    def place(self) -> str:
        return f"{self.project.name} / {self.name}"

    @property
    def is_production(self) -> bool:
        return self.name == PRODUCTION

    @property
    def is_preview(self) -> bool:
        return self.preview_repository is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= clock.now()

    def become_preview(self, *, of: Environment, repository: str, number: int) -> None:
        self.preview_of, self.preview_repository, self.preview_number = of.id, repository, number

    def set_previews(self, enabled: bool) -> None:
        self.previews_enabled = enabled

    def expire(self, at: datetime) -> None:
        self.expires_at = at


@dataclass(slots=True, eq=False)
class Application(IDEntity[ApplicationID]):
    environment: Environment
    name: str  # also the hostname other applications in the environment use
    config: AppConfig
    created_at: datetime
    # What the user wants; the reconcile loop respects it.
    stopped: bool = False
    deleting: bool = False
    runtime_status: RuntimeStatus = RuntimeStatus.NONE

    @classmethod
    def create(cls, *, environment: Environment, name: str, config: AppConfig) -> Application:
        return cls(
            id=ApplicationID(), environment=environment, name=name, config=config, created_at=clock.now()
        )

    @property
    def label(self) -> str:
        return f"{self.name} ({self.environment.place})"

    @property
    def service_name(self) -> str:
        """In telemetry."""
        return f"{self.environment.project.service_prefix}{self.name}"

    @property
    def volume_names(self) -> dict[str, str]:
        """Docker volume name by the name the user gave it."""
        return {volume.name: self.volume_name(volume.name) for volume in self.config.volumes}

    def volume_name(self, name: str) -> str:
        return f"ad-vol-{self.id.value.hex[-12:]}-{name}"

    def configure(self, changes: dict[str, Any]) -> None:
        self.config = AppConfig.from_dict({**self.config.to_dict(), **changes})

    def set_stopped(self, stopped: bool) -> None:
        self.stopped = stopped

    def mark_deleting(self) -> None:
        self.deleting = True

    def report(self, status: RuntimeStatus) -> None:
        self.runtime_status = status


@dataclass(slots=True, eq=False)
class Variable(IDEntity[VariableID]):
    """The value is always encrypted. `is_secret` decides whether the API ever shows it again."""

    application_id: ApplicationID
    name: str
    value: str
    is_secret: bool
    # Also given to the build: as a build argument, or as a secret mount when is_secret.
    is_build: bool

    @classmethod
    def create(
        cls, *, application_id: ApplicationID, name: str, value: str | None, is_secret: bool, is_build: bool
    ) -> Variable:
        if value is None:
            raise VariableNeedsValue(f"{name} has no value")
        return cls(
            id=VariableID(),
            application_id=application_id,
            name=name,
            value=value,
            is_secret=is_secret,
            is_build=is_build,
        )

    def change(self, *, value: str | None, is_secret: bool, is_build: bool) -> None:
        """None keeps the stored value."""
        if self.is_secret and not is_secret and value is None:
            raise VariableNeedsValue(f"Enter a new value for {self.name} to stop treating it as a secret")
        self.is_secret, self.is_build = is_secret, is_build
        if value is not None:
            self.value = value
