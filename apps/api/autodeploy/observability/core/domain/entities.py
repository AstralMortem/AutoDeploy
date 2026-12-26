from dataclasses import dataclass
from datetime import datetime

from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity


@dataclass(slots=True, eq=False)
class Dashboard(IDEntity[DashboardID]):
    name: str
    description: str
    content: DashboardContent
    created_at: datetime
    built_in: bool = False  # part of the platform: an upgrade may change it, users cannot

    @classmethod
    def create(cls, *, name: str, description: str, content: DashboardContent) -> Dashboard:
        return cls(
            id=DashboardID(), name=name, description=description, content=content, created_at=clock.now()
        )

    def change(self, *, name: str, description: str, content: DashboardContent) -> None:
        self.name, self.description, self.content = name, description, content
