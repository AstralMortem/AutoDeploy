from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from autodeploy.core.db import Entity
from autodeploy.projects.models import Application


class Domain(Entity):
    __tablename__ = "domains"

    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    hostname: Mapped[str] = mapped_column(String(253), unique=True)
    https: Mapped[bool] = mapped_column(default=True)
    # True once a request to the hostname provably reached this server. Until then no certificate is
    # requested: failed attempts count against Let's Encrypt's limits.
    verified: Mapped[bool] = mapped_column(default=False)
    message: Mapped[str | None] = mapped_column(Text)
    # Set only for DNS records this platform created, so it never deletes anybody else's.
    cloudflare_zone: Mapped[str | None] = mapped_column(String(64))
    cloudflare_record: Mapped[str | None] = mapped_column(String(64))

    application: Mapped[Application] = relationship(lazy="joined")
