from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from autodeploy.observability.core.domain.entities import Dashboard
from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.observability.core.domain.value_objects import DashboardContent, DashboardVariable, Panel
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class SearchLogsQuery(Query):
    application_id: ApplicationID
    hours: int
    search: str
    level: str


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
