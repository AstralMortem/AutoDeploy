"""Read-only queries to Loki, Prometheus and Tempo. They have no login: only the platform reaches them."""

import asyncio
import base64
import json
import math
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from autodeploy.observability.core.application.exceptions import InvalidPanelQuery, NotInstalled, StackFailed
from autodeploy.observability.core.application.ports import ITelemetry
from autodeploy.observability.core.application.queries import (
    LogLineDTO,
    MetricsRow,
    PanelDataDTO,
    SearchLogsQuery,
    SearchTracesQuery,
    SeriesDTO,
    SpanDTO,
    TableRowDTO,
    TraceDTO,
    Values,
)
from autodeploy.observability.core.domain.enums import DataSource, PanelKind
from autodeploy.observability.core.domain.value_objects import DashboardVariable, Panel
from autodeploy.observability.infrastructure.panels import fill, fill_gaps, name_series, series_of
from autodeploy.projects.core.domain.entities import Application

LOKI = "http://obs-loki:3100"
PROMETHEUS = "http://obs-prometheus:9090"
TEMPO = "http://obs-tempo:3200"
POINTS = 120
MAX_LINES = 1000
MAX_SERIES = 30  # more cannot be told apart in a chart
MAX_ROWS = 500


async def get(url: str, **params: Any) -> Any:
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            response = await http.get(url, params=params)
    except httpx.HTTPError as error:
        raise StackFailed(f"The observability stack is not reachable: {type(error).__name__}") from error
    if response.status_code in (400, 422):
        try:
            message = response.json()["error"]  # Prometheus; Loki answers in plain text
        except ValueError, KeyError, TypeError:
            message = response.text
        raise InvalidPanelQuery(str(message)[:500])
    if response.status_code == 404 and url.startswith(f"{TEMPO}/api/traces/"):
        return {"batches": []}  # unknown or expired; the ids of most Sentry SDKs are not in Tempo
    if response.is_error:
        raise StackFailed(f"The observability stack answered {response.status_code}: {response.text[:200]}")
    return response.json()


class GrafanaTelemetry(ITelemetry):
    def __init__(self, *, installed: bool) -> None:
        self._installed = installed

    async def _get(self, url: str, **params: Any) -> Any:
        if not self._installed:
            raise NotInstalled("The observability stack is not installed")
        return await get(url, **params)

    async def logs(self, query: SearchLogsQuery) -> list[LogLineDTO]:
        logql = f'{{app_id="{query.application_id}"}}'
        if query.search:
            # LogQL strings are quoted like JSON.
            logql += f" |= {json.dumps(query.search, ensure_ascii=False)}"
        if query.level:
            logql += f' | level=~"(?i){query.level[:4]}.*"'  # warn, WARNING, ...
        if query.around:
            middle = int(query.around.timestamp())
            return await self._lines(logql, (middle - 60) * 10**9, (middle + 60) * 10**9)
        return await self._lines(logql, time.time_ns() - query.hours * 3600 * 10**9)

    async def _lines(self, logql: str, start: int, end: int | None = None) -> list[LogLineDTO]:
        until = {"end": end} if end else {}
        found = await self._get(
            f"{LOKI}/loki/api/v1/query_range", query=logql, start=start, limit=MAX_LINES, **until
        )
        if found["data"].get("resultType", "streams") != "streams":
            raise InvalidPanelQuery("This query returns numbers. Use another kind of panel")
        lines = [
            LogLineDTO(
                at=datetime.fromtimestamp(int(at) / 1e9, UTC),
                service=stream["stream"].get("service"),
                level=stream["stream"].get("level"),
                text=text,
                trace_id=stream["stream"].get("trace_id"),
            )
            for stream in found["data"]["result"]
            for at, text in stream["values"]
        ]
        return sorted(lines, key=lambda line: line.at)

    async def metrics(self, application: Application, containers: list[str], hours: int) -> list[MetricsRow]:
        by_name = f'name=~"{"|".join(containers)}"'
        spans = (
            f'service="{application.service_name}",deployment_environment="{application.environment.name}",'
            'span_kind="SPAN_KIND_SERVER"'
        )
        end = int(time.time())
        step = max(15, hours * 3600 // POINTS)
        window = f"{max(60, step)}s"
        calls = "traces_spanmetrics_calls_total"
        queries = {
            "cpu": f"sum(rate(container_cpu_usage_seconds_total{{{by_name}}}[{window}]))",
            "memory": f"sum(container_memory_working_set_bytes{{{by_name}}})",
            "requests": f"sum(rate({calls}{{{spans}}}[{window}]))",
            "errors": f'sum(rate({calls}{{{spans},status_code="STATUS_CODE_ERROR"}}[{window}]))',
            "p95": "1000 * histogram_quantile(0.95, sum by (le) "
            f"(rate(traces_spanmetrics_latency_bucket{{{spans}}}[{window}])))",
        }
        url = f"{PROMETHEUS}/api/v1/query_range"
        start = end - hours * 3600
        answers = await asyncio.gather(
            *(self._get(url, query=query, start=start, end=end, step=step) for query in queries.values())
        )
        rows: dict[int, MetricsRow] = {}
        for name, answer in zip(queries, answers, strict=True):
            for series in answer["data"]["result"]:
                for at, raw in series["values"]:
                    value = float(raw)
                    row = rows.setdefault(int(at), {"at": at * 1000, **dict.fromkeys(queries)})
                    row[name] = value if math.isfinite(value) else None
        return [rows[at] for at in sorted(rows)]

    async def traces(self, query: SearchTracesQuery) -> list[TraceDTO]:
        conditions = [f'resource.autodeploy.app_id = "{query.application_id}"']
        if query.errors:
            conditions.append("status = error")
        if query.min_ms:
            conditions.append(f"duration >= {query.min_ms}ms")
        end = int(time.time())
        traceql = f"{{ {' && '.join(conditions)} }}"
        start = end - query.hours * 3600
        found = await self._get(f"{TEMPO}/api/search", q=traceql, start=start, end=end, limit=50)
        result = [
            TraceDTO(
                id=trace["traceID"],
                name=trace.get("rootTraceName", "(still running)"),
                service=trace.get("rootServiceName", ""),
                started_at=datetime.fromtimestamp(int(trace["startTimeUnixNano"]) / 1e9, UTC),
                duration_ms=trace.get("durationMs", 0),
            )
            for trace in found.get("traces") or []
        ]
        return sorted(result, key=lambda trace: trace.started_at, reverse=True)

    async def panel(self, panel: Panel, hours: int, values: Values) -> PanelDataDTO:
        end, seconds = int(time.time()), hours * 3600
        step = max(15, seconds // POINTS)
        # Four scrapes: a rate needs at least two, also when one is late.
        window = max(60, step)
        queries = [fill(query.expression, values, window=window, seconds=seconds) for query in panel.queries]
        if panel.kind is PanelKind.TEXT:
            return PanelDataDTO()
        if panel.kind is PanelKind.LOGS:
            lines = await self._lines(queries[0], (end - seconds) * 10**9)
            return PanelDataDTO(lines=lines, truncated=len(lines) >= MAX_LINES)
        url = f"{PROMETHEUS}/api/v1/query"
        if panel.source is DataSource.LOKI:
            url = f"{LOKI}/loki/api/v1/query"
        params: dict[str, Any] = {"time": end}
        if panel.kind is PanelKind.LINE:
            url, params = f"{url}_range", {"start": end - seconds, "end": end, "step": step}
        answers = await asyncio.gather(*(self._get(url, query=query, **params) for query in queries))
        if panel.kind is PanelKind.TABLE:
            rows = _merge(answers)
            return PanelDataDTO(rows=rows[:MAX_ROWS], truncated=len(rows) > MAX_ROWS)
        series = [
            SeriesDTO(label=name_series(panel.queries[index].label, labels), query=index, points=points)
            for index, answer in enumerate(answers)
            for labels, points in series_of(answer)
        ]
        if panel.kind is PanelKind.LINE:
            series = fill_gaps(series, start=(end - seconds) * 1000, end=end * 1000, step=step * 1000)
        return PanelDataDTO(series=series[:MAX_SERIES], truncated=len(series) > MAX_SERIES)

    async def values(self, variable: DashboardVariable) -> list[str]:
        if variable.source is DataSource.LOKI:
            url = f"{LOKI}/loki/api/v1/label/{variable.field}/values"
            params = {"query": variable.selector} if variable.selector else {}
        else:
            url = f"{PROMETHEUS}/api/v1/label/{variable.field}/values"
            params = {"match[]": variable.selector} if variable.selector else {}
        found = await self._get(url, **params)
        return sorted(found.get("data") or [])

    async def trace(self, trace_id: str) -> list[SpanDTO]:
        found = await self._get(f"{TEMPO}/api/traces/{trace_id}")
        spans: list[tuple[int, str, dict[str, Any]]] = []
        for batch in found["batches"]:
            attributes = {a["key"]: a["value"] for a in batch["resource"].get("attributes", [])}
            service = attributes.get("service.name", {}).get("stringValue", "")
            for scope in batch["scopeSpans"]:
                spans += [(int(span["startTimeUnixNano"]), service, span) for span in scope["spans"]]
        spans.sort(key=lambda item: item[0])
        return [
            SpanDTO(
                id=_hex(span["spanId"]),
                parent_id=_hex(span["parentSpanId"]) if span.get("parentSpanId") else None,
                name=span["name"],
                service=service,
                offset_ms=(start - spans[0][0]) / 1e6,
                duration_ms=(int(span["endTimeUnixNano"]) - start) / 1e6,
                error=span.get("status", {}).get("code") == "STATUS_CODE_ERROR",
            )
            for start, service, span in spans
        ]


def _merge(answers: list[dict[str, Any]]) -> list[TableRowDTO]:
    """One row per set of labels, one value per query."""
    rows: dict[tuple[tuple[str, str], ...], list[float | None]] = {}
    for index, answer in enumerate(answers):
        for labels, points in series_of(answer):
            key = tuple(sorted((name, value) for name, value in labels.items() if name != "__name__"))
            rows.setdefault(key, [None] * len(answers))[index] = points[-1][1]
    return [TableRowDTO(labels=dict(key), values=rows[key]) for key in sorted(rows)]


def _hex(value: str) -> str:
    """Tempo returns ids in base64."""
    return base64.b64decode(value).hex()
