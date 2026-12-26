from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from autodeploy.core.db import Entity
from autodeploy.projects.models import Application, Environment


class Resource(Entity):
    """A database, Redis namespace or RabbitMQ vhost on one of the shared services."""

    __tablename__ = "resources"
    __table_args__ = (UniqueConstraint("environment_id", "name"),)

    environment_id: Mapped[UUID] = mapped_column(ForeignKey("environments.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(16))  # postgres | redis | rabbitmq
    status: Mapped[str] = mapped_column(String(16), default="provisioning")  # -> ready | failed | deleting
    error: Mapped[str | None] = mapped_column(Text)
    password: Mapped[str] = mapped_column(Text)  # encrypted
    usage: Mapped[dict[str, Any]] = mapped_column(default=dict)

    environment: Mapped[Environment] = relationship(lazy="joined")
    links: Mapped[list[ResourceLink]] = relationship(back_populates="resource", lazy="selectin")

    @property
    def identifier(self) -> str:
        """Database, role, vhost, ACL user and key prefix all use this name."""
        return f"r_{self.id.hex[-12:]}"


class ResourceLink(Entity):
    """An application uses a resource: its connection URL is injected as `variable`."""

    __tablename__ = "resource_links"
    __table_args__ = (UniqueConstraint("application_id", "variable"),)

    application_id: Mapped[UUID] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    # RESTRICT: a resource in use cannot be deleted, whatever the code above it does.
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id", ondelete="RESTRICT"), index=True)
    variable: Mapped[str] = mapped_column(String(128))
    scheme: Mapped[str] = mapped_column(String(32))

    resource: Mapped[Resource] = relationship(back_populates="links", lazy="joined")
    application: Mapped[Application] = relationship(lazy="joined")
