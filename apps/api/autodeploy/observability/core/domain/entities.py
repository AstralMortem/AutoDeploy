from dataclasses import dataclass
from datetime import datetime

from autodeploy.observability.core.domain.enums import IssueLevel, IssueStatus
from autodeploy.observability.core.domain.ids import DashboardID, IssueID
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.projects.core.domain.ids import ApplicationID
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


@dataclass(slots=True, eq=False)
class Issue(IDEntity[IssueID]):
    """Errors with the same cause. Created by the repository, which counts them in one statement."""

    application_id: ApplicationID
    title: str
    culprit: str  # where in the code
    level: IssueLevel
    status: IssueStatus
    count: int
    first_seen: datetime
    last_seen: datetime
    release: str | None  # of the newest event

    def set_status(self, status: IssueStatus) -> None:
        self.status = status
