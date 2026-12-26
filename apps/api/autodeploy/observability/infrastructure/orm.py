from typing import Any

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from autodeploy.shared.infrastructure.db.orm import EntityORM


class DashboardORM(EntityORM):
    __tablename__ = "dashboards"

    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[dict[str, Any]]  # variables and panels
