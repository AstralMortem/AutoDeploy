from dataclasses import dataclass
from datetime import datetime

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
