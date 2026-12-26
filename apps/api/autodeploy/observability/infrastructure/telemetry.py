"""Read-only queries to Loki, Prometheus and Tempo. They have no login: only the platform reaches them."""

import asyncio
import base64
import json
import math
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from autodeploy.observability.core.application.exceptions import NotInstalled, StackFailed
from autodeploy.observability.core.application.ports import ITelemetry
from autodeploy.observability.core.application.queries import (
    LogLineDTO,
    MetricsRow,
    SearchLogsQuery,
    SearchTracesQuery,
    SpanDTO,
    TraceDTO,
)
from autodeploy.projects.core.domain.entities import Application

LOKI = "http://obs-loki:3100"
PROMETHEUS = "http://obs-prometheus:9090"
TEMPO = "http://obs-tempo:3200"
POINTS = 120


async def get(url: str, **params: Any) -> Any:
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            response = await http.get(url, params=params)
    except httpx.HTTPError as error:
        raise StackFailed(f"The observability stack is not reachable: {type(error).__name__}") from error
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
        start = time.time_ns() - query.hours * 3600 * 10**9
        found = await self._get(f"{LOKI}/loki/api/v1/query_range", query=logql, start=start, limit=1000)
        lines = [
            LogLineDTO(
                at=datetime.fromtimestamp(int(at) / 1e9, UTC),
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


def _hex(value: str) -> str:
    """Tempo returns ids in base64."""
    return base64.b64decode(value).hex()
