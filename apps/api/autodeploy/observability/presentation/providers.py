from typing import Annotated

from autodeploy.observability.core.application.handlers import (
    GetMetricsQueryHandler,
    GetTraceQueryHandler,
    SearchLogsQueryHandler,
    SearchTracesQueryHandler,
)
from autodeploy.observability.infrastructure.telemetry import GrafanaTelemetry
from autodeploy.shared.infrastructure.config import get_config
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
