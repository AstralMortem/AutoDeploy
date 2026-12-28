from dataclasses import asdict, dataclass, fields
from pathlib import PurePosixPath
from typing import Any

from autodeploy.projects.core.domain.enums import BuildStrategy, DeployStrategy, Source
from autodeploy.projects.core.domain.schedule import Schedule
from autodeploy.shared.core.domain.value_objects import ValueObject

STATIC_PORT = 80  # what the generated image of a static site listens on

_REQUIRED = {
    Source.IMAGE: ("image",),
    Source.GITHUB: ("installation_id", "repository", "branch"),
    Source.GIT: ("git_url", "branch"),
}


@dataclass(slots=True, frozen=True)
class Volume:
    name: str
    path: str


@dataclass(slots=True, frozen=True)
class AppJob:
    """A command that runs in a container of its own, with everything the application has."""

    name: str
    command: str
    schedule: str | None = None  # None: only when somebody starts it
    timeout_minutes: int = 60


@dataclass(slots=True, frozen=True)
class AppConfig(ValueObject):
    """Everything a user can configure on an application. Fields depend on each other, so a change
    is only valid if the whole result is."""

    source: Source = Source.IMAGE
    image: str | None = None
    installation_id: int | None = None
    repository: str | None = None
    git_url: str | None = None
    branch: str | None = None
    auto_deploy: bool = True
    watch_paths: tuple[str, ...] = ()
    build_strategy: BuildStrategy = BuildStrategy.DOCKERFILE
    build_context: str = "."
    dockerfile_path: str = "Dockerfile"
    build_command: str | None = None
    static_output: str = "dist"
    start_command: str | None = None
    port: int | None = None
    health_path: str | None = None
    health_timeout: int = 60
    metrics_port: int | None = None
    metrics_path: str = "/metrics"
    memory_mb: int = 512
    cpus: float = 1.0
    volumes: tuple[Volume, ...] = ()
    strategy: DeployStrategy = DeployStrategy.ROLLING
    # Unlike the rest these need no deployment to apply.
    jobs: tuple[AppJob, ...] = ()

    @classmethod
    def field_names(cls) -> tuple[str, ...]:
        return tuple(field.name for field in fields(cls))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        """Settings added by an upgrade are missing in older snapshots and get their defaults."""
        values = {name: data[name] for name in cls.field_names() if name in data}
        for name, convert in (
            ("source", Source),
            ("build_strategy", BuildStrategy),
            ("strategy", DeployStrategy),
            ("watch_paths", tuple),
        ):
            if name in values:
                values[name] = convert(values[name])
        if "volumes" in values:
            values["volumes"] = tuple(
                Volume(name=item["name"], path=item["path"]) for item in values["volumes"]
            )
        if "jobs" in values:
            values["jobs"] = tuple(AppJob(**item) for item in values["jobs"])
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        """Plain JSON types."""
        return {
            **asdict(self),
            "source": self.source.value,
            "build_strategy": self.build_strategy.value,
            "strategy": self.strategy.value,
            "watch_paths": list(self.watch_paths),
            "volumes": [asdict(volume) for volume in self.volumes],
            "jobs": [asdict(job) for job in self.jobs],
        }

    def validate(self) -> None:
        if self.is_built and self.build_strategy is BuildStrategy.STATIC:
            object.__setattr__(self, "port", STATIC_PORT)
        if self.health_path and not self.port:
            raise ValueError("a health check path needs a port")
        if self.volumes and self.strategy is DeployStrategy.ROLLING:
            raise ValueError("applications with volumes must use the recreate strategy")
        for name in _REQUIRED[self.source]:
            if not getattr(self, name):
                raise ValueError(f"{name.replace('_', ' ')} is required")
        for name in ("name", "path"):
            values = [getattr(volume, name) for volume in self.volumes]
            if len(set(values)) != len(values):
                raise ValueError(f"volume {name}s must be unique")
        if len({job.name for job in self.jobs}) != len(self.jobs):
            raise ValueError("job names must be unique")
        for job in self.jobs:
            if job.schedule is not None:
                try:
                    Schedule.parse(job.schedule)
                except ValueError as error:
                    raise ValueError(f"job {job.name}: {error}") from None

    def job(self, name: str) -> AppJob | None:
        return next((job for job in self.jobs if job.name == name), None)

    @property
    def is_built(self) -> bool:
        """Built here from a repository, instead of pulled."""
        return self.source is not Source.IMAGE

    def watches(self, files: list[str] | None) -> bool:
        """Whether a push that changed `files` (None: unknown) concerns this application."""
        if not self.watch_paths or files is None:
            return True
        return any(PurePosixPath(name).full_match(pattern) for name in files for pattern in self.watch_paths)
