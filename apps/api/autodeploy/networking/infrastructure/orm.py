from uuid import UUID

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.shared.infrastructure.db.orm import EntityORM


class DomainORM(EntityORM):
    __tablename__ = "domains"

    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    hostname: Mapped[str] = mapped_column(String(253), unique=True)
    https: Mapped[bool] = mapped_column(default=True)
    verified: Mapped[bool] = mapped_column(default=False)
    message: Mapped[str | None] = mapped_column(Text)
    cloudflare_zone: Mapped[str | None] = mapped_column(String(64))
    cloudflare_record: Mapped[str | None] = mapped_column(String(64))
