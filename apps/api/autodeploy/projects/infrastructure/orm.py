from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from autodeploy.shared.infrastructure.db.orm import BaseORM, EntityORM


class ProjectORM(EntityORM):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")


class ProjectMemberORM(BaseORM):
    __tablename__ = "project_members"

    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    level: Mapped[str] = mapped_column(String(16))


class EnvironmentORM(EntityORM):
    __tablename__ = "environments"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    # Pull requests get a copy of this environment. At most one per project.
    previews_enabled: Mapped[bool] = mapped_column(default=False)
    # Set on such a copy. RESTRICT: previews go before their template does.
    preview_of: Mapped[UUID | None] = mapped_column(ForeignKey("environments.id", ondelete="RESTRICT"))
    preview_repository: Mapped[str | None] = mapped_column(String(200))
    preview_number: Mapped[int | None]
    expires_at: Mapped[datetime | None]  # in the past: being deleted
    project: Mapped[ProjectORM] = relationship(lazy="joined")


class ApplicationORM(EntityORM):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("environment_id", "name"),)

    # RESTRICT: containers must be removed by a worker job before the rows go.
    environment_id: Mapped[UUID] = mapped_column(ForeignKey("environments.id", ondelete="RESTRICT"))
    # Also the hostname other applications in the environment use.
    name: Mapped[str] = mapped_column(String(40))

    source: Mapped[str] = mapped_column(String(16))  # image | github | git
    image: Mapped[str | None] = mapped_column(String(300))
    # Not a foreign key: reinstalling the GitHub App changes ids, and must not delete applications.
    installation_id: Mapped[int | None] = mapped_column(BigInteger)
    repository: Mapped[str | None] = mapped_column(String(200), index=True)
    git_url: Mapped[str | None] = mapped_column(String(300))
    branch: Mapped[str | None] = mapped_column(String(250))
    auto_deploy: Mapped[bool] = mapped_column(default=True)
    watch_paths: Mapped[list[Any]] = mapped_column(default=list)  # empty: every push deploys

    build_strategy: Mapped[str] = mapped_column(String(16), default="dockerfile")  # dockerfile | static
    build_context: Mapped[str] = mapped_column(String(200), default=".")
    dockerfile_path: Mapped[str] = mapped_column(String(200), default="Dockerfile")
    build_command: Mapped[str | None] = mapped_column(Text)
    static_output: Mapped[str] = mapped_column(String(200), default="dist")

    metrics_port: Mapped[int | None]  # Prometheus metrics; scraped inside the environment's network
    metrics_path: Mapped[str] = mapped_column(String(200), default="/metrics")

    start_command: Mapped[str | None] = mapped_column(Text)
    port: Mapped[int | None]  # none: a worker without inbound traffic
    health_path: Mapped[str | None] = mapped_column(String(200))
    health_timeout: Mapped[int] = mapped_column(default=60)
    memory_mb: Mapped[int] = mapped_column(default=512)
    cpus: Mapped[float] = mapped_column(default=1.0)
    volumes: Mapped[list[Any]] = mapped_column(default=list)  # [{"name": ..., "path": ...}]
    strategy: Mapped[str] = mapped_column(String(16), default="rolling")
    jobs: Mapped[list[Any]] = mapped_column(default=list)  # the fields of AppJob

    # What the user wants; the reconcile loop respects it.
    stopped: Mapped[bool] = mapped_column(default=False)
    deleting: Mapped[bool] = mapped_column(default=False)
    # Reported by the worker: running | starting | crashing | stopped | none
    runtime_status: Mapped[str] = mapped_column(String(16), default="none")

    environment: Mapped[EnvironmentORM] = relationship(lazy="joined")


class VariableORM(EntityORM):
    __tablename__ = "variables"
    __table_args__ = (UniqueConstraint("application_id", "name"),)

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(128))
    value: Mapped[str] = mapped_column(Text)
    is_secret: Mapped[bool]
    # Also given to the build: as a build argument, or as a secret mount when is_secret.
    is_build: Mapped[bool] = mapped_column(default=False)
