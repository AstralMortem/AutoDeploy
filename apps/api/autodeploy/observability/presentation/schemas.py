from datetime import datetime

from autodeploy.shared.presentation.http.schemas import Response


class Status(Response):
    enabled: bool
    grafana_url: str | None


class LogLine(Response):
    at: datetime
    level: str | None
    text: str
    trace_id: str | None


class Trace(Response):
    id: str
    name: str
    service: str
    started_at: datetime
    duration_ms: int


class Span(Response):
    id: str
    parent_id: str | None
    name: str
    service: str
    offset_ms: float
    duration_ms: float
    error: bool
