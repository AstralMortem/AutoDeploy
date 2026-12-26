from datetime import datetime

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.db.orm import BaseORM


class GitHubInstallationORM(BaseORM):
    __tablename__ = "github_installations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)  # GitHub's id
    account: Mapped[str] = mapped_column(String(100))
    suspended: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class GitHubEventORM(BaseORM):
    """Every accepted webhook. The key makes a redelivery a no-op."""

    __tablename__ = "github_events"

    delivery_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event: Mapped[str] = mapped_column(String(64))
    repository: Mapped[str | None] = mapped_column(String(200))
    result: Mapped[str] = mapped_column(String(200), default="received")
    created_at: Mapped[datetime] = mapped_column(default=clock.now, index=True)
