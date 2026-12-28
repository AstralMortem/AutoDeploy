from dataclasses import replace
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.exceptions import RequestValidationError
from pydantic import TypeAdapter, ValidationError

from autodeploy.identity.presentation.security import CurrentAccess, current_user, require_admin
from autodeploy.observability.core.application.commands import (
    DeleteAlertRuleCommand,
    DeleteDashboardCommand,
    SetIssueStatusCommand,
)
from autodeploy.observability.core.application.queries import (
    GetDashboardQuery,
    GetErrorSetupQuery,
    GetIssueQuery,
    GetMetricsQuery,
    GetTraceQuery,
    ListAlertRulesQuery,
    ListDashboardsQuery,
    ListIssuesQuery,
    ListValuesQuery,
    PreviewPanelQuery,
    PreviewValuesQuery,
    QueryPanelQuery,
    SearchLogsQuery,
    SearchTracesQuery,
)
from autodeploy.observability.core.domain.enums import IssueStatus
from autodeploy.observability.core.domain.ids import AlertRuleID, DashboardID, IssueID
from autodeploy.observability.presentation import exchange, providers
from autodeploy.observability.presentation.exchange import (
    DashboardFormat,
    ImportIn,
    MonitoringImport,
    RuleFormat,
)
from autodeploy.observability.presentation.schemas import (
    AlertRuleIn,
    AlertRules,
    DashboardIn,
    DashboardOut,
    DashboardSummary,
    DashboardVariable,
    ErrorIssue,
    ErrorIssueDetails,
    ErrorSetup,
    IssueStatusIn,
    LogLine,
    Panel,
    PanelData,
    Span,
    Status,
    Trace,
)
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.presentation.http.schemas import download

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
    return Status(enabled=get_config().observability)


@router.get("/applications/{application_id}/telemetry/logs")
async def logs(
    application_id: UUID,
    handler: providers.SearchLogs,
    hours: Hours = 1,
    search: Annotated[str, Query(max_length=200)] = "",
    level: Literal["", "debug", "info", "warning", "error", "critical"] = "",
    around: datetime | None = None,
) -> list[LogLine]:
    """Newest 1000 lines, oldest first. Includes containers that no longer exist."""
    query = SearchLogsQuery(
        ApplicationID(application_id), hours=hours, search=search, level=level, around=around
    )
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
    trace_id: Annotated[str, Path(pattern=r"^[0-9a-f]{1,32}$")],
    handler: providers.GetTrace,
    access: CurrentAccess,
) -> list[Span]:
    """All spans, in order of their start."""
    return [Span.from_dto(span) for span in await handler.handle(GetTraceQuery(trace_id, access.projects))]


@router.get("/dashboards")
async def list_dashboards(handler: providers.ListDashboards, access: CurrentAccess) -> list[DashboardSummary]:
    found = await handler.handle(ListDashboardsQuery())
    return [DashboardSummary.from_dto(item) for item in found if access.sees_named(item.name)]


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


@router.get("/dashboards/{dashboard_id}/export")
async def export_dashboard(
    dashboard_id: UUID, handler: providers.GetDashboard, format: DashboardFormat = "autodeploy"
) -> Response:
    """The dashboard as JSON for Grafana, or as a part of an autodeploy.yaml."""
    dashboard = await handler.handle(GetDashboardQuery(DashboardID(dashboard_id)))
    content = exchange.export_dashboard(dashboard, format)
    return download(content, f"{dashboard.name}.{'json' if format == 'grafana' else 'yaml'}")


@router.get("/errors")
async def list_errors(
    handler: providers.ListIssues,
    access: CurrentAccess,
    status: IssueStatus = IssueStatus.OPEN,
    environment_id: UUID | None = None,
    application_id: UUID | None = None,
) -> list[ErrorIssue]:
    """The 200 seen most recently."""
    query = ListIssuesQuery(
        status=status,
        environment_id=EnvironmentID(environment_id) if environment_id else None,
        application_id=ApplicationID(application_id) if application_id else None,
        projects=access.projects,
    )
    return [ErrorIssue.from_dto(issue) for issue in await handler.handle(query)]


@router.get("/errors/{issue_id}")
async def get_error(issue_id: UUID, handler: providers.GetIssue) -> ErrorIssueDetails:
    return ErrorIssueDetails.from_dto(await handler.handle(GetIssueQuery(IssueID(issue_id))))


@router.put("/errors/{issue_id}/status", status_code=204)
async def set_error_status(issue_id: UUID, body: IssueStatusIn, handler: providers.SetIssueStatus) -> None:
    await handler.handle(SetIssueStatusCommand(IssueID(issue_id), body.status))


@router.get("/applications/{application_id}/errors/setup")
async def error_setup(application_id: UUID, handler: providers.GetErrorSetup) -> ErrorSetup:
    return ErrorSetup.from_dto(await handler.handle(GetErrorSetupQuery(ApplicationID(application_id))))


@router.get("/alerts/rules")
async def list_alert_rules(handler: providers.ListAlertRules, access: CurrentAccess) -> AlertRules:
    found = await handler.handle(ListAlertRulesQuery())
    rules = [rule for rule in found.rules if access.sees_named(rule.name)]
    return AlertRules.from_dto(replace(found, rules=rules))


@router.get("/alerts/rules/export")
async def export_alert_rules(
    handler: providers.ListAlertRules, access: CurrentAccess, format: RuleFormat = "autodeploy"
) -> Response:
    """All alert rules for Grafana or Prometheus, or as a part of an autodeploy.yaml."""
    found = (await handler.handle(ListAlertRulesQuery())).rules
    rules = [rule for rule in found if access.sees_named(rule.name)]
    return download(exchange.export_rules(rules, format), f"alerts-{format}.yaml")


@router.post("/monitoring/convert")
def convert_monitoring(body: ImportIn) -> MonitoringImport:
    """Dashboards and alert rules of Grafana, and rule files of Prometheus or Loki, as ours. Saves nothing."""
    return MonitoringImport.read(body.content)


@router.post("/alerts/rules", status_code=204, dependencies=_admin)
async def create_alert_rule(body: AlertRuleIn, handler: providers.SaveAlertRule) -> None:
    await handler.handle(body.to_dto(None))


@router.put("/alerts/rules/{rule_id}", status_code=204, dependencies=_admin)
async def update_alert_rule(rule_id: UUID, body: AlertRuleIn, handler: providers.SaveAlertRule) -> None:
    await handler.handle(body.to_dto(rule_id))


@router.delete("/alerts/rules/{rule_id}", status_code=204, dependencies=_admin)
async def delete_alert_rule(rule_id: UUID, handler: providers.DeleteAlertRule) -> None:
    await handler.handle(DeleteAlertRuleCommand(AlertRuleID(rule_id)))
