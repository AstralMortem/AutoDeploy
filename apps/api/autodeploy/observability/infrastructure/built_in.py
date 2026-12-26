"""Dashboards that come with the platform."""

import json
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from autodeploy.observability.core.domain.entities import Dashboard
from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.observability.core.domain.value_objects import DashboardContent


@lru_cache
def built_in_dashboards() -> tuple[Dashboard, ...]:
    return tuple(
        Dashboard(
            id=DashboardID(UUID(item["id"])),
            name=item["name"],
            description=item["description"],
            content=DashboardContent.from_dict(item["content"]),
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
            built_in=True,
        )
        for item in json.loads(Path(__file__).with_suffix(".json").read_text())
    )
