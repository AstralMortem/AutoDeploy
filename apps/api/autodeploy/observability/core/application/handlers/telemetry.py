from autodeploy.observability.core.application.ports import IObservabilityUnitOfWork, ITelemetry
from autodeploy.observability.core.application.queries import (
    GetMetricsQuery,
    GetTraceQuery,
    LogLineDTO,
    MetricsRow,
    SearchLogsQuery,
    SearchTracesQuery,
    SpanDTO,
    TraceDTO,
)
from autodeploy.projects.core.application.services import get_application, visible_applications
from autodeploy.shared.core.application.handlers import QueryHandler

DEPLOYMENTS = 50


class _TelemetryQueries:
    def __init__(self, uow: IObservabilityUnitOfWork, telemetry: ITelemetry) -> None:
        self._uow = uow
        self._telemetry = telemetry


class SearchLogsQueryHandler(_TelemetryQueries, QueryHandler[SearchLogsQuery, list[LogLineDTO]]):
    async def handle(self, query: SearchLogsQuery) -> list[LogLineDTO]:
        async with self._uow:
            await get_application(self._uow, query.application_id)
        return await self._telemetry.logs(query)


class GetMetricsQueryHandler(_TelemetryQueries, QueryHandler[GetMetricsQuery, list[MetricsRow]]):
    async def handle(self, query: GetMetricsQuery) -> list[MetricsRow]:
        async with self._uow:
            application = await get_application(self._uow, query.application_id)
            # cAdvisor knows containers by name, and every deployment has its own.
            deployments = await self._uow.deployments.list_newest(DEPLOYMENTS, application.id)
        containers = [deployment.container for deployment in deployments]
        return await self._telemetry.metrics(application, containers, query.hours)


class SearchTracesQueryHandler(_TelemetryQueries, QueryHandler[SearchTracesQuery, list[TraceDTO]]):
    async def handle(self, query: SearchTracesQuery) -> list[TraceDTO]:
        async with self._uow:
            await get_application(self._uow, query.application_id)
        return await self._telemetry.traces(query)


class GetTraceQueryHandler(_TelemetryQueries, QueryHandler[GetTraceQuery, list[SpanDTO]]):
    async def handle(self, query: GetTraceQuery) -> list[SpanDTO]:
        spans = await self._telemetry.trace(query.trace_id)
        if query.projects is None:
            return spans
        async with self._uow:  # a trace can lead through applications of other projects
            visible = {item.service_name for item in await visible_applications(self._uow, query.projects)}
        return [span for span in spans if span.service in visible]
