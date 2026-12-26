from typing import Annotated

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
from autodeploy.observability.infrastructure.telemetry import GrafanaTelemetry
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork


def _telemetry() -> GrafanaTelemetry:
    return GrafanaTelemetry(installed=get_config().observability)


SearchLogs = Annotated[
    SearchLogsQueryHandler, provide(lambda: SearchLogsQueryHandler(SAUnitOfWork(), _telemetry()))
]
GetMetrics = Annotated[
    GetMetricsQueryHandler, provide(lambda: GetMetricsQueryHandler(SAUnitOfWork(), _telemetry()))
]
SearchTraces = Annotated[
    SearchTracesQueryHandler, provide(lambda: SearchTracesQueryHandler(SAUnitOfWork(), _telemetry()))
]
GetTrace = Annotated[GetTraceQueryHandler, provide(lambda: GetTraceQueryHandler(_telemetry()))]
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
    provide(lambda: QueryPanelQueryHandler(SAUnitOfWork(), built_in_dashboards(), _telemetry())),
]
ListValues = Annotated[
    ListValuesQueryHandler,
    provide(lambda: ListValuesQueryHandler(SAUnitOfWork(), built_in_dashboards(), _telemetry())),
]
PreviewPanel = Annotated[PreviewPanelQueryHandler, provide(lambda: PreviewPanelQueryHandler(_telemetry()))]
PreviewValues = Annotated[PreviewValuesQueryHandler, provide(lambda: PreviewValuesQueryHandler(_telemetry()))]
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
