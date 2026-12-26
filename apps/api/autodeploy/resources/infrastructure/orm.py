from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.shared.infrastructure.db.orm import EntityORM


class ResourceORM(EntityORM):
    __tablename__ = "resources"
    __table_args__ = (UniqueConstraint("environment_id", "name"),)

    environment_id: Mapped[UUID] = mapped_column(ForeignKey("environments.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="provisioning")
    error: Mapped[str | None] = mapped_column(Text)
    password: Mapped[str] = mapped_column(Text)  # encrypted
    usage: Mapped[dict[str, Any]] = mapped_column(default=dict)


class ResourceLinkORM(EntityORM):
    __tablename__ = "resource_links"
    __table_args__ = (UniqueConstraint("application_id", "variable"),)

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    # RESTRICT: a resource in use cannot be deleted, whatever the code above it does.
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id", ondelete="RESTRICT"), index=True)
    variable: Mapped[str] = mapped_column(String(128))
    scheme: Mapped[str] = mapped_column(String(32))
