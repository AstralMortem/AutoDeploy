import asyncio
import base64
import json
import math
import time
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel
from sqlalchemy import select

from autodeploy.core.config import get_config
from autodeploy.core.db import Db
from autodeploy.deployments.models import Deployment
from autodeploy.identity.auth import current_user
from autodeploy.observability.client import LOKI, PROMETHEUS, TEMPO, get
from autodeploy.projects.service import get_application

router = APIRouter(tags=["observability"], dependencies=[Depends(current_user)])

Hours = Annotated[int, Query(ge=1, le=24 * 7)]
POINTS = 120


class Status(BaseModel):
    enabled: bool
    grafana_url: str | None


class LogLine(BaseModel):
    at: datetime
    level: str | None
    text: str
    trace_id: str | None


class Trace(BaseModel):
    id: str
    name: str
    service: str
    started_at: datetime
    duration_ms: int


class Span(BaseModel):
    id: str
    parent_id: str | None
    name: str
    service: str
    offset_ms: float
    duration_ms: float
    error: bool


@router.get("/observability")
async def status() -> Status:
    config = get_config()
    url = f"https://{config.grafana_domain}" if config.observability and config.grafana_domain else None
    return Status(enabled=config.observability, grafana_url=url)


@router.get("/applications/{application_id}/telemetry/logs")
async def logs(
    application_id: UUID,
    db: Db,
    hours: Hours = 1,
    search: Annotated[str, Query(max_length=200)] = "",
    level: Literal["", "debug", "info", "warning", "error", "critical"] = "",
) -> list[LogLine]:
    """Newest 1000 lines, oldest first. Includes containers that no longer exist."""
    await get_application(db, application_id)
    query = f'{{app_id="{application_id}"}}'
    if search:
        query += f" |= {json.dumps(search, ensure_ascii=False)}"  # LogQL strings are quoted like JSON
    if level:
        query += f' | level=~"(?i){level[:4]}.*"'  # warn, WARNING, ...
    start = time.time_ns() - hours * 3600 * 10**9
    found = await get(f"{LOKI}/loki/api/v1/query_range", query=query, start=start, limit=1000)
    lines = [
        LogLine(
            at=datetime.fromtimestamp(int(at) / 1e9, UTC),
            level=stream["stream"].get("level"),
            text=text,
            trace_id=stream["stream"].get("trace_id"),
        )
        for stream in found["data"]["result"]
        for at, text in stream["values"]
    ]
    return sorted(lines, key=lambda line: line.at)


@router.get("/applications/{application_id}/telemetry/metrics")
async def metrics(application_id: UUID, db: Db, hours: Hours = 1) -> list[dict[str, float | None]]:
    """One row per moment: cpu (cores), memory (bytes), requests and errors (per second), p95 (ms)."""
    application = await get_application(db, application_id)
    # cAdvisor knows containers by name, and every deployment has its own.
    deployments = await db.scalars(
        select(Deployment)
        .where(Deployment.application_id == application_id)
        .order_by(Deployment.id.desc())
        .limit(50)
    )
    by_name = f'name=~"{"|".join(row.container for row in deployments)}"'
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
        *(get(url, query=query, start=start, end=end, step=step) for query in queries.values())
    )
    rows: dict[int, dict[str, float | None]] = {}
    for name, answer in zip(queries, answers, strict=True):
        for series in answer["data"]["result"]:
            for at, raw in series["values"]:
                value = float(raw)
                row = rows.setdefault(int(at), {"at": at * 1000, **dict.fromkeys(queries)})
                row[name] = value if math.isfinite(value) else None
    return [rows[at] for at in sorted(rows)]


@router.get("/applications/{application_id}/telemetry/traces")
async def traces(
    application_id: UUID,
    db: Db,
    hours: Hours = 1,
    errors: bool = False,
    min_ms: Annotated[int, Query(ge=0, le=3_600_000)] = 0,
) -> list[Trace]:
    await get_application(db, application_id)
    conditions = [f'resource.autodeploy.app_id = "{application_id}"']
    if errors:
        conditions.append("status = error")
    if min_ms:
        conditions.append(f"duration >= {min_ms}ms")
    end = int(time.time())
    query = f"{{ {' && '.join(conditions)} }}"
    found = await get(f"{TEMPO}/api/search", q=query, start=end - hours * 3600, end=end, limit=50)
    result = [
        Trace(
            id=trace["traceID"],
            name=trace.get("rootTraceName", "(still running)"),
            service=trace.get("rootServiceName", ""),
            started_at=datetime.fromtimestamp(int(trace["startTimeUnixNano"]) / 1e9, UTC),
            duration_ms=trace.get("durationMs", 0),
        )
        for trace in found.get("traces") or []
    ]
    return sorted(result, key=lambda trace: trace.started_at, reverse=True)


@router.get("/traces/{trace_id}")
async def trace(trace_id: Annotated[str, Path(pattern=r"^[0-9a-f]{1,32}$")]) -> list[Span]:
    """All spans, in order of their start."""
    found = await get(f"{TEMPO}/api/traces/{trace_id}")
    spans: list[tuple[int, str, dict[str, Any]]] = []
    for batch in found["batches"]:
        attributes = {a["key"]: a["value"] for a in batch["resource"].get("attributes", [])}
        service = attributes.get("service.name", {}).get("stringValue", "")
        for scope in batch["scopeSpans"]:
            spans += [(int(span["startTimeUnixNano"]), service, span) for span in scope["spans"]]
    spans.sort(key=lambda item: item[0])
    return [
        Span(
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
