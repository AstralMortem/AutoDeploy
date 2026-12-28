from typing import Annotated

from autodeploy.observability.core.application.handlers.alerts import (
    DeleteAlertRuleCommandHandler,
    ListAlertRulesQueryHandler,
    SaveAlertRuleCommandHandler,
)
from autodeploy.observability.core.application.handlers.dashboards import (
    CreateDashboardCommandHandler,
    DeleteDashboardCommandHandler,
    GetDashboardQueryHandler,
    ListDashboardsQueryHandler,
    ListValuesQueryHandler,
    PreviewPanelQueryHandler,
    PreviewValuesQueryHandler,
    QueryPanelQueryHandler,
    UpdateDashboardCommandHandler,
)
from autodeploy.observability.core.application.handlers.errors import (
    GetErrorSetupQueryHandler,
    GetIssueQueryHandler,
    ListIssuesQueryHandler,
    RecordErrorsCommandHandler,
    SetIssueStatusCommandHandler,
)
from autodeploy.observability.core.application.handlers.telemetry import (
    GetMetricsQueryHandler,
    GetTraceQueryHandler,
    SearchLogsQueryHandler,
    SearchTracesQueryHandler,
)
from autodeploy.observability.infrastructure.built_in import built_in_dashboards
from autodeploy.observability.infrastructure.telemetry import StackTelemetry
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork


def get_telemetry() -> StackTelemetry:
    return StackTelemetry(installed=get_config().observability)


SearchLogs = Annotated[
    SearchLogsQueryHandler, provide(lambda: SearchLogsQueryHandler(SAUnitOfWork(), get_telemetry()))
]
GetMetrics = Annotated[
    GetMetricsQueryHandler, provide(lambda: GetMetricsQueryHandler(SAUnitOfWork(), get_telemetry()))
]
SearchTraces = Annotated[
    SearchTracesQueryHandler, provide(lambda: SearchTracesQueryHandler(SAUnitOfWork(), get_telemetry()))
]
GetTrace = Annotated[
    GetTraceQueryHandler, provide(lambda: GetTraceQueryHandler(SAUnitOfWork(), get_telemetry()))
]
ListDashboards = Annotated[
    ListDashboardsQueryHandler,
    provide(lambda: ListDashboardsQueryHandler(SAUnitOfWork(), built_in_dashboards())),
]
GetDashboard = Annotated[
    GetDashboardQueryHandler, provide(lambda: GetDashboardQueryHandler(SAUnitOfWork(), built_in_dashboards()))
]
CreateDashboard = Annotated[
    CreateDashboardCommandHandler,
    provide(lambda: CreateDashboardCommandHandler(SAUnitOfWork(), built_in_dashboards())),
]
UpdateDashboard = Annotated[
    UpdateDashboardCommandHandler,
    provide(lambda: UpdateDashboardCommandHandler(SAUnitOfWork(), built_in_dashboards())),
]
DeleteDashboard = Annotated[
    DeleteDashboardCommandHandler,
    provide(lambda: DeleteDashboardCommandHandler(SAUnitOfWork(), built_in_dashboards())),
]
QueryPanel = Annotated[
    QueryPanelQueryHandler,
    provide(lambda: QueryPanelQueryHandler(SAUnitOfWork(), built_in_dashboards(), get_telemetry())),
]
ListValues = Annotated[
    ListValuesQueryHandler,
    provide(lambda: ListValuesQueryHandler(SAUnitOfWork(), built_in_dashboards(), get_telemetry())),
]
PreviewPanel = Annotated[PreviewPanelQueryHandler, provide(lambda: PreviewPanelQueryHandler(get_telemetry()))]
PreviewValues = Annotated[
    PreviewValuesQueryHandler, provide(lambda: PreviewValuesQueryHandler(get_telemetry()))
]
ListIssues = Annotated[ListIssuesQueryHandler, provide(lambda: ListIssuesQueryHandler(SAUnitOfWork()))]
GetIssue = Annotated[GetIssueQueryHandler, provide(lambda: GetIssueQueryHandler(SAUnitOfWork()))]
RecordErrors = Annotated[
    RecordErrorsCommandHandler, provide(lambda: RecordErrorsCommandHandler(SAUnitOfWork()))
]
SetIssueStatus = Annotated[
    SetIssueStatusCommandHandler, provide(lambda: SetIssueStatusCommandHandler(SAUnitOfWork()))
]
GetErrorSetup = Annotated[
    GetErrorSetupQueryHandler, provide(lambda: GetErrorSetupQueryHandler(SAUnitOfWork(), get_cipher()))
]
ListAlertRules = Annotated[
    ListAlertRulesQueryHandler, provide(lambda: ListAlertRulesQueryHandler(SAUnitOfWork()))
]
SaveAlertRule = Annotated[
    SaveAlertRuleCommandHandler, provide(lambda: SaveAlertRuleCommandHandler(SAUnitOfWork(), get_telemetry()))
]
DeleteAlertRule = Annotated[
    DeleteAlertRuleCommandHandler, provide(lambda: DeleteAlertRuleCommandHandler(SAUnitOfWork()))
]
