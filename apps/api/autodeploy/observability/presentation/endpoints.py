from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from fastapi.exceptions import RequestValidationError
from pydantic import TypeAdapter, ValidationError

from autodeploy.identity.presentation.security import current_user, require_admin
from autodeploy.observability.core.application.commands import DeleteDashboardCommand
from autodeploy.observability.core.application.queries import (
    GetDashboardQuery,
    GetMetricsQuery,
    GetTraceQuery,
    ListDashboardsQuery,
    ListValuesQuery,
    PreviewPanelQuery,
    PreviewValuesQuery,
    QueryPanelQuery,
    SearchLogsQuery,
    SearchTracesQuery,
)
from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.observability.presentation import providers
from autodeploy.observability.presentation.schemas import (
    DashboardIn,
    DashboardOut,
    DashboardSummary,
    DashboardVariable,
    LogLine,
    Panel,
    PanelData,
    Span,
    Status,
    Trace,
)
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.infrastructure.config import get_config

router = APIRouter(tags=["observability"], dependencies=[Depends(current_user)])

Hours = Annotated[int, Query(ge=1, le=24 * 7)]


def _json(name: str, type_: Any, default: Any = ...) -> Any:
    """A JSON query parameter. Not a body: the audit log would keep every POST."""

    def parse(raw: Annotated[str, Query(alias=name, max_length=60_000)] = default) -> Any:
        try:
            return TypeAdapter(type_).validate_json(raw)
        except ValidationError as error:
            details = error.errors(include_url=False, include_context=False)
            raise RequestValidationError(
                [{**item, "loc": ("query", name, *item["loc"])} for item in details]
            ) from None

    return Depends(parse)


Values = Annotated[dict[str, list[str]], _json("values", dict[str, list[str]], "{}")]
_admin = [Depends(require_admin)]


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


@router.get("/dashboards")
async def list_dashboards(handler: providers.ListDashboards) -> list[DashboardSummary]:
    return [DashboardSummary.from_dto(item) for item in await handler.handle(ListDashboardsQuery())]


@router.post("/dashboards", status_code=201, dependencies=_admin)
async def create_dashboard(body: DashboardIn, handler: providers.CreateDashboard) -> DashboardOut:
    return DashboardOut.from_dto(await handler.handle(body.to_create()))


@router.get("/dashboards/preview/panel", dependencies=_admin)
async def preview_panel(
    panel: Annotated[Panel, _json("panel", Panel)],
    handler: providers.PreviewPanel,
    values: Values,
    hours: Hours = 1,
) -> PanelData:
    """The data of a panel that is not saved yet."""
    return PanelData.from_dto(await handler.handle(PreviewPanelQuery(panel.to_domain(), hours, values)))


@router.get("/dashboards/preview/values", dependencies=_admin)
async def preview_values(
    variable: Annotated[DashboardVariable, _json("variable", DashboardVariable)],
    handler: providers.PreviewValues,
) -> list[str]:
    return await handler.handle(PreviewValuesQuery(variable.to_domain()))


@router.get("/dashboards/{dashboard_id}")
async def get_dashboard(dashboard_id: UUID, handler: providers.GetDashboard) -> DashboardOut:
    return DashboardOut.from_dto(await handler.handle(GetDashboardQuery(DashboardID(dashboard_id))))


@router.put("/dashboards/{dashboard_id}", status_code=204, dependencies=_admin)
async def update_dashboard(dashboard_id: UUID, body: DashboardIn, handler: providers.UpdateDashboard) -> None:
    await handler.handle(body.to_update(dashboard_id))


@router.delete("/dashboards/{dashboard_id}", status_code=204, dependencies=_admin)
async def delete_dashboard(dashboard_id: UUID, handler: providers.DeleteDashboard) -> None:
    await handler.handle(DeleteDashboardCommand(DashboardID(dashboard_id)))


@router.get("/dashboards/{dashboard_id}/panels/{index}")
async def panel_data(
    dashboard_id: UUID,
    index: Annotated[int, Path(ge=0)],
    handler: providers.QueryPanel,
    values: Values,
    hours: Hours = 1,
) -> PanelData:
    query = QueryPanelQuery(DashboardID(dashboard_id), index, hours, values)
    return PanelData.from_dto(await handler.handle(query))


@router.get("/dashboards/{dashboard_id}/variables/{name}")
async def variable_values(dashboard_id: UUID, name: str, handler: providers.ListValues) -> list[str]:
    return await handler.handle(ListValuesQuery(DashboardID(dashboard_id), name))
