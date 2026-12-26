from typing import Protocol

from autodeploy.deployments.core.domain.repository import IDeploymentRepository
from autodeploy.observability.core.application.queries import (
    LogLineDTO,
    MetricsRow,
    PanelDataDTO,
    SearchLogsQuery,
    SearchTracesQuery,
    SpanDTO,
    TraceDTO,
    Values,
)
from autodeploy.observability.core.domain.repository import (
    IAlertRuleRepository,
    IDashboardRepository,
    IIssueRepository,
)
from autodeploy.observability.core.domain.value_objects import DashboardVariable, Panel
from autodeploy.operations.core.application.ports import IEventsUnitOfWork
from autodeploy.projects.core.application.ports import IApplicationsUnitOfWork
from autodeploy.projects.core.domain.entities import Application


class IObservabilityUnitOfWork(IApplicationsUnitOfWork, IEventsUnitOfWork, Protocol):
    @property
    def deployments(self) -> IDeploymentRepository: ...
    @property
    def dashboards(self) -> IDashboardRepository: ...
    @property
    def alert_rules(self) -> IAlertRuleRepository: ...
    @property
    def issues(self) -> IIssueRepository: ...


class ITelemetry(Protocol):
    async def logs(self, query: SearchLogsQuery) -> list[LogLineDTO]:
        """Newest 1000 lines, oldest first. Includes containers that no longer exist."""
        ...

    async def metrics(self, application: Application, containers: list[str], hours: int) -> list[MetricsRow]:
        """One row per moment: cpu (cores), memory (bytes), requests and errors (per second), p95 (ms)."""
        ...

    async def traces(self, query: SearchTracesQuery) -> list[TraceDTO]: ...

    async def trace(self, trace_id: str) -> list[SpanDTO]:
        """All spans, in order of their start."""
        ...

    async def panel(self, panel: Panel, hours: int, values: Values) -> PanelDataDTO: ...
    async def values(self, variable: DashboardVariable) -> list[str]: ...
