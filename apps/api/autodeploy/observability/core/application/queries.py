from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from autodeploy.observability.core.domain.alerts import Breach, RuleContent
from autodeploy.observability.core.domain.entities import Dashboard, Issue
from autodeploy.observability.core.domain.enums import IssueLevel, IssueStatus, RuleStatus
from autodeploy.observability.core.domain.ids import DashboardID, IssueID
from autodeploy.observability.core.domain.value_objects import DashboardContent, DashboardVariable, Panel
from autodeploy.projects.core.domain.entities import Application
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class SearchLogsQuery(Query):
    application_id: ApplicationID
    hours: int
    search: str
    level: str
    around: datetime | None = None  # the minute before and after, instead of the last hours


@dataclass(slots=True, frozen=True)
class GetMetricsQuery(Query):
    application_id: ApplicationID
    hours: int


@dataclass(slots=True, frozen=True)
class SearchTracesQuery(Query):
    application_id: ApplicationID
    hours: int
    errors: bool
    min_ms: int


@dataclass(slots=True, frozen=True)
class GetTraceQuery(Query):
    trace_id: str
    projects: frozenset[UUID] | None = None  # None: of all


@dataclass(slots=True, frozen=True)
class LogLineDTO(QueryResultDTO):
    at: datetime
    service: str | None
    level: str | None
    text: str
    trace_id: str | None


@dataclass(slots=True, frozen=True)
class TraceDTO(QueryResultDTO):
    id: str
    name: str
    service: str
    started_at: datetime
    duration_ms: int


@dataclass(slots=True, frozen=True)
class SpanDTO(QueryResultDTO):
    id: str
    parent_id: str | None
    name: str
    service: str
    offset_ms: float
    duration_ms: float
    error: bool


type MetricsRow = dict[str, float | None]
type Values = Mapping[str, Sequence[str]]  # chosen values by variable; none: everything


@dataclass(slots=True, frozen=True)
class ListDashboardsQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class GetDashboardQuery(Query):
    dashboard_id: DashboardID


@dataclass(slots=True, frozen=True)
class QueryPanelQuery(Query):
    dashboard_id: DashboardID
    index: int
    hours: int
    values: Values


@dataclass(slots=True, frozen=True)
class PreviewPanelQuery(Query):
    panel: Panel
    hours: int
    values: Values


@dataclass(slots=True, frozen=True)
class ListValuesQuery(Query):
    dashboard_id: DashboardID
    variable: str


@dataclass(slots=True, frozen=True)
class PreviewValuesQuery(Query):
    variable: DashboardVariable


@dataclass(slots=True, frozen=True)
class DashboardResultDTO(QueryResultDTO):
    id: UUID
    name: str
    description: str
    built_in: bool
    content: DashboardContent

    @classmethod
    def from_entity(cls, dashboard: Dashboard) -> DashboardResultDTO:
        return cls(
            id=dashboard.id.value,
            name=dashboard.name,
            description=dashboard.description,
            built_in=dashboard.built_in,
            content=dashboard.content,
        )


@dataclass(slots=True, frozen=True)
class SeriesDTO(QueryResultDTO):
    label: str
    query: int  # index of the query it comes from
    points: list[tuple[int, float | None]]  # milliseconds since 1970, value


@dataclass(slots=True, frozen=True)
class TableRowDTO(QueryResultDTO):
    labels: dict[str, str]
    values: list[float | None]  # one per query


@dataclass(slots=True, frozen=True)
class PanelDataDTO(QueryResultDTO):
    """Which list is filled depends on the kind of the panel."""

    series: list[SeriesDTO] = field(default_factory=list)
    rows: list[TableRowDTO] = field(default_factory=list)
    lines: list[LogLineDTO] = field(default_factory=list)
    truncated: bool = False


@dataclass(slots=True, frozen=True)
class ListIssuesQuery(Query):
    status: IssueStatus
    environment_id: EnvironmentID | None
    application_id: ApplicationID | None
    projects: frozenset[UUID] | None = None  # None: of all


@dataclass(slots=True, frozen=True)
class GetIssueQuery(Query):
    issue_id: IssueID


@dataclass(slots=True, frozen=True)
class GetErrorSetupQuery(Query):
    application_id: ApplicationID


@dataclass(slots=True, frozen=True)
class IssueResultDTO(QueryResultDTO):
    id: UUID
    application_id: UUID
    application: str
    place: str  # project / environment
    title: str
    culprit: str
    level: IssueLevel
    status: IssueStatus
    count: int
    first_seen: datetime
    last_seen: datetime
    release: str | None

    @classmethod
    def from_entity(cls, issue: Issue, application: Application) -> IssueResultDTO:
        return cls(
            id=issue.id.value,
            application_id=application.id.value,
            application=application.name,
            place=application.environment.place,
            title=issue.title,
            culprit=issue.culprit,
            level=issue.level,
            status=issue.status,
            count=issue.count,
            first_seen=issue.first_seen,
            last_seen=issue.last_seen,
            release=issue.release,
        )


@dataclass(slots=True, frozen=True)
class IssueDetailsDTO(QueryResultDTO):
    issue: IssueResultDTO
    events: list[tuple[datetime, dict[str, Any]]]  # newest first


@dataclass(slots=True, frozen=True)
class ErrorSetupDTO(QueryResultDTO):
    dsn: str  # for code that runs on this server
    public_dsn: str | None  # for code in browsers; needs a domain for the panel


@dataclass(slots=True, frozen=True)
class ListAlertRulesQuery(Query):
    pass


@dataclass(slots=True, frozen=True)
class AlertRuleDTO(QueryResultDTO):
    id: UUID
    name: str
    enabled: bool
    content: RuleContent
    status: RuleStatus
    error: str
    breaches: list[Breach]


@dataclass(slots=True, frozen=True)
class AlertRulesDTO(QueryResultDTO):
    checked_at: datetime | None
    rules: list[AlertRuleDTO]
