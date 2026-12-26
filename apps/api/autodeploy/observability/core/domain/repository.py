from collections.abc import Iterable
from datetime import datetime
from typing import Any, Protocol

from autodeploy.observability.core.domain.alerts import AlertRule
from autodeploy.observability.core.domain.entities import Dashboard, Issue
from autodeploy.observability.core.domain.enums import IssueStatus
from autodeploy.observability.core.domain.ids import AlertRuleID, DashboardID, IssueID
from autodeploy.observability.core.domain.reports import ErrorReport
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.domain.repository import IRepository


class IDashboardRepository(IRepository[Dashboard, DashboardID], Protocol):
    async def list_all(self) -> list[Dashboard]: ...


class IAlertRuleRepository(IRepository[AlertRule, AlertRuleID], Protocol):
    async def list_all(self) -> list[AlertRule]: ...


class IIssueRepository(IRepository[Issue, IssueID], Protocol):
    async def record(self, application_id: ApplicationID, report: ErrorReport, now: datetime) -> None:
        """Count the event, and keep the newest ones. A resolved issue opens again."""
        ...

    async def list_newest(
        self,
        limit: int,
        *,
        status: IssueStatus,
        application_ids: Iterable[ApplicationID] | None,
    ) -> list[Issue]:
        """None: of all applications."""
        ...

    async def list_events(self, id: IssueID) -> list[tuple[datetime, dict[str, Any]]]:
        """Newest first."""
        ...

    async def take_unannounced(self) -> list[Issue]:
        """Open ones that are new or happened again. Each is returned once."""
        ...

    async def purge(self, before: datetime) -> None: ...
