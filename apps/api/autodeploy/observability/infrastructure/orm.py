from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.shared.infrastructure.db.orm import EntityORM


class DashboardORM(EntityORM):
    __tablename__ = "dashboards"

    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict[str, Any]]  # variables and panels


class AlertRuleORM(EntityORM):
    __tablename__ = "alert_rules"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    enabled: Mapped[bool]
    content: Mapped[dict[str, Any]]


class IssueORM(EntityORM):
    __tablename__ = "issues"
    __table_args__ = (
        UniqueConstraint("application_id", "fingerprint"),
        Index("ix_issues_status_last_seen", "status", "last_seen"),
    )

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(300))
    culprit: Mapped[str] = mapped_column(String(300))
    level: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    count: Mapped[int] = mapped_column(BigInteger)
    last_seen: Mapped[datetime]
    release: Mapped[str | None] = mapped_column(String(200))
    announced: Mapped[bool]  # a notification was sent, or was not wanted


class IssueEventORM(EntityORM):
    __tablename__ = "issue_events"

    issue_id: Mapped[UUID] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True)
    content: Mapped[dict[str, Any]]
