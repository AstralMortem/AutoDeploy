from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from autodeploy.core.db import Base, Entity, utcnow
from autodeploy.core.errors import ConflictError
from autodeploy.projects.models import Application

IN_PROGRESS = ("queued", "cloning", "building", "deploying", "health_check")
_ENDS = {"failed", "cancelled"}
# Every in-progress state may return to "queued": that is a worker restart picking the job up again.
TRANSITIONS: dict[str, set[str]] = {
    "queued": {"cloning", "deploying", *_ENDS},
    "cloning": {"queued", "building", *_ENDS},
    "building": {"queued", "deploying", *_ENDS},
    "deploying": {"queued", "health_check", *_ENDS},
    "health_check": {"queued", "active", *_ENDS},
    "active": {"superseded", "rolled_back"},
}


class Deployment(Entity):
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
    trigger: Mapped[str] = mapped_column(
        String(16)
    )  # manual | push | pull_request | rollback | credentials | restore
    created_by: Mapped[str] = mapped_column(String(320))
    image: Mapped[str | None] = mapped_column(String(300))
    ref: Mapped[str | None] = mapped_column(String(250))  # branch, tag or commit that was asked for
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    commit_message: Mapped[str | None] = mapped_column(Text)
    github_id: Mapped[int | None] = mapped_column(BigInteger)
    github_check_id: Mapped[int | None] = mapped_column(BigInteger)
    # Application settings and (encrypted) user variables as they were when the deployment was created.
    config: Mapped[dict[str, Any]]
    variables: Mapped[str] = mapped_column(Text)
    rollback_of: Mapped[UUID | None] = mapped_column(ForeignKey("deployments.id", ondelete="SET NULL"))
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    application: Mapped[Application] = relationship(lazy="joined")

    @property
    def container(self) -> str:
        return f"ad-{self.application.name}-{self.id.hex[-10:]}"

    def move_to(self, status: str) -> None:
        if status not in TRANSITIONS.get(self.status, set()):
            raise ConflictError(f"A deployment cannot go from {self.status} to {status}")
        self.status = status
        if status in _ENDS or status == "active":
            self.finished_at = utcnow()


class DeploymentLog(Base):
    __tablename__ = "deployment_logs"
    __table_args__ = (Index(None, "deployment_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    deployment_id: Mapped[UUID] = mapped_column(ForeignKey("deployments.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    stage: Mapped[str] = mapped_column(String(16))
    line: Mapped[str] = mapped_column(Text)
