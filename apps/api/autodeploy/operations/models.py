from datetime import datetime

from sqlalchemy import Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.core.db import Entity


class Event(Entity):
    """Something an administrator should know. With a `key` it is an alert that stays open until resolved."""

    __tablename__ = "events"
    __table_args__ = (
        Index(
            "uq_events_open",
            "key",
            unique=True,
            postgresql_where=text("key IS NOT NULL AND resolved_at IS NULL"),
        ),
    )

    level: Mapped[str] = mapped_column(String(16))  # info | warning | error
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str | None] = mapped_column(String(200))  # path in the panel
    key: Mapped[str | None] = mapped_column(String(200))
    resolved_at: Mapped[datetime | None]


class AuditEntry(Entity):
    """Who changed what. Bodies are not kept: they contain passwords and variables."""

    __tablename__ = "audit_log"

    email: Mapped[str] = mapped_column(String(320))
    ip: Mapped[str] = mapped_column(String(64))
    method: Mapped[str] = mapped_column(String(8))
    path: Mapped[str] = mapped_column(String(300))
    status: Mapped[int]
