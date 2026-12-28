from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.db.orm import BaseORM, EntityORM


class DeploymentORM(EntityORM):
    __tablename__ = "deployments"
    __table_args__ = (
        Index(None, "application_id", "created_at"),
        # The database guarantees at most one live deployment per application.
        Index(
            "uq_deployments_active", "application_id", unique=True, postgresql_where=text("status = 'active'")
        ),
    )

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    trigger: Mapped[str] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(String(320))
    image: Mapped[str | None] = mapped_column(String(300))
    ref: Mapped[str | None] = mapped_column(String(250))
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    commit_message: Mapped[str | None] = mapped_column(Text)
    github_id: Mapped[int | None] = mapped_column(BigInteger)
    github_check_id: Mapped[int | None] = mapped_column(BigInteger)
    config: Mapped[dict[str, Any]]
    variables: Mapped[str] = mapped_column(Text)  # encrypted
    rollback_of: Mapped[UUID | None] = mapped_column(ForeignKey("deployments.id", ondelete="SET NULL"))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class JobRunORM(EntityORM):
    __tablename__ = "job_runs"
    __table_args__ = (Index(None, "application_id", "name", "id"),)

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    command: Mapped[str] = mapped_column(Text)
    timeout_minutes: Mapped[int]
    created_by: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(16))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    exit_code: Mapped[int | None]
    error: Mapped[str | None] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text, default="")


class DeploymentLogORM(BaseORM):
    __tablename__ = "deployment_logs"
    __table_args__ = (Index(None, "deployment_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    deployment_id: Mapped[UUID] = mapped_column(ForeignKey("deployments.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    stage: Mapped[str] = mapped_column(String(16))
    line: Mapped[str] = mapped_column(Text)
