from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from autodeploy.identity.presentation.security import current_user
from autodeploy.observability.core.application.queries import (
    GetMetricsQuery,
    GetTraceQuery,
    SearchLogsQuery,
    SearchTracesQuery,
)
from autodeploy.observability.presentation import providers
from autodeploy.observability.presentation.schemas import LogLine, Span, Status, Trace
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.infrastructure.config import get_config

router = APIRouter(tags=["observability"], dependencies=[Depends(current_user)])

Hours = Annotated[int, Query(ge=1, le=24 * 7)]


@router.get("/observability")
async def status() -> Status:
    config = get_config()
    url = f"https://{config.grafana_domain}" if config.observability and config.grafana_domain else None
    return Status(enabled=config.observability, grafana_url=url)


@router.get("/applications/{application_id}/telemetry/logs")
async def logs(
    application_id: UUID,
    handler: providers.SearchLogs,
    hours: Hours = 1,
    search: Annotated[str, Query(max_length=200)] = "",
    level: Literal["", "debug", "info", "warning", "error", "critical"] = "",
) -> list[LogLine]:
    """Newest 1000 lines, oldest first. Includes containers that no longer exist."""
    query = SearchLogsQuery(ApplicationID(application_id), hours=hours, search=search, level=level)
    return [LogLine.from_dto(line) for line in await handler.handle(query)]


@router.get("/applications/{application_id}/telemetry/metrics")
async def metrics(
    application_id: UUID, handler: providers.GetMetrics, hours: Hours = 1
) -> list[dict[str, float | None]]:
    """One row per moment: cpu (cores), memory (bytes), requests and errors (per second), p95 (ms)."""
    return await handler.handle(GetMetricsQuery(ApplicationID(application_id), hours))


@router.get("/applications/{application_id}/telemetry/traces")
async def traces(
    application_id: UUID,
    handler: providers.SearchTraces,
    hours: Hours = 1,
    errors: bool = False,
    min_ms: Annotated[int, Query(ge=0, le=3_600_000)] = 0,
) -> list[Trace]:
    query = SearchTracesQuery(ApplicationID(application_id), hours=hours, errors=errors, min_ms=min_ms)
    return [Trace.from_dto(trace) for trace in await handler.handle(query)]


@router.get("/traces/{trace_id}")
async def trace(
    trace_id: Annotated[str, Path(pattern=r"^[0-9a-f]{1,32}$")], handler: providers.GetTrace
) -> list[Span]:
    """All spans, in order of their start."""
    return [Span.from_dto(span) for span in await handler.handle(GetTraceQuery(trace_id))]
