from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from autodeploy.core.db import Base, Entity

Role = Literal["admin", "member"]


class User(Entity):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(16))


class Session(Entity):
    __tablename__ = "sessions"

    # SHA-256 of the cookie value, so a database leak does not leak sessions.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime]
    user: Mapped[User] = relationship(lazy="joined")


class FailedLogin(Entity):
    __tablename__ = "failed_logins"
    __table_args__ = (Index(None, "subject", "created_at"),)

    subject: Mapped[str] = mapped_column(String(340))  # "email:..." or "ip:..."


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]]
