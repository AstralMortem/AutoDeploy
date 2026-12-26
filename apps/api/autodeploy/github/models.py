from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.core.db import Base, utcnow


class GitHubInstallation(Base):
    __tablename__ = "github_installations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)  # GitHub's id
    account: Mapped[str] = mapped_column(String(100))
    suspended: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class GitHubEvent(Base):
    """Every accepted webhook. The key makes a redelivery a no-op."""

    __tablename__ = "github_events"

    delivery_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event: Mapped[str] = mapped_column(String(64))
    repository: Mapped[str | None] = mapped_column(String(200))
    result: Mapped[str] = mapped_column(String(200), default="received")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class GitHubApp(BaseModel):
    """Stored in settings under "github_app"; the last two fields are encrypted."""

    id: int
    slug: str
    name: str
    html_url: str
    private_key: str
    webhook_secret: str
