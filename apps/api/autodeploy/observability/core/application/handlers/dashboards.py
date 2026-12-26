from collections.abc import Sequence

from autodeploy.observability.core.application.commands import (
    CreateDashboardCommand,
    DeleteDashboardCommand,
    UpdateDashboardCommand,
)
from autodeploy.observability.core.application.exceptions import (
    DashboardIsBuiltIn,
    DashboardNameTaken,
    DashboardNotFound,
)
from autodeploy.observability.core.application.ports import IObservabilityUnitOfWork, ITelemetry
from autodeploy.observability.core.application.queries import (
    DashboardResultDTO,
    GetDashboardQuery,
    ListDashboardsQuery,
    ListValuesQuery,
    PanelDataDTO,
    PreviewPanelQuery,
    PreviewValuesQuery,
    QueryPanelQuery,
)
from autodeploy.observability.core.domain.entities import Dashboard
from autodeploy.observability.core.domain.enums import VariableKind
from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


class _Dashboards:
    """Those that come with the platform, and those of the users."""

    def __init__(self, uow: IObservabilityUnitOfWork, built_in: Sequence[Dashboard]) -> None:
        self._uow = uow
        self._built_in = built_in

    async def _list(self) -> list[Dashboard]:
        return [*self._built_in, *await self._uow.dashboards.list_all()]

    async def _get(self, id: DashboardID) -> Dashboard:
        for dashboard in self._built_in:
            if dashboard.id == id:
                return dashboard
        dashboard_or_none = await self._uow.dashboards.get(id)
        if dashboard_or_none is None:
            raise DashboardNotFound("Dashboard not found")
        return dashboard_or_none

    async def _get_own(self, id: DashboardID) -> Dashboard:
        dashboard = await self._get(id)
        if dashboard.built_in:
            raise DashboardIsBuiltIn("This dashboard comes with AutoDeploy. Duplicate it to change it")
        return dashboard

    async def _ensure_free(self, name: str, id: DashboardID | None = None) -> None:
        if any(item.name == name and item.id != id for item in await self._list()):
            raise DashboardNameTaken(f"A dashboard named {name} already exists")


class ListDashboardsQueryHandler(_Dashboards, QueryHandler[ListDashboardsQuery, list[DashboardResultDTO]]):
    async def handle(self, query: ListDashboardsQuery) -> list[DashboardResultDTO]:
        async with self._uow:
            return [DashboardResultDTO.from_entity(item) for item in await self._list()]


class GetDashboardQueryHandler(_Dashboards, QueryHandler[GetDashboardQuery, DashboardResultDTO]):
    async def handle(self, query: GetDashboardQuery) -> DashboardResultDTO:
        async with self._uow:
            return DashboardResultDTO.from_entity(await self._get(query.dashboard_id))


class CreateDashboardCommandHandler(_Dashboards, CommandHandler[CreateDashboardCommand, DashboardResultDTO]):
    async def handle(self, cmd: CreateDashboardCommand) -> DashboardResultDTO:
        async with self._uow:
            await self._ensure_free(cmd.name)
            dashboard = Dashboard.create(name=cmd.name, description=cmd.description, content=cmd.content)
            await self._uow.dashboards.add(dashboard)
            await self._uow.commit()
        return DashboardResultDTO.from_entity(dashboard)


class UpdateDashboardCommandHandler(_Dashboards, CommandHandler[UpdateDashboardCommand, None]):
    async def handle(self, cmd: UpdateDashboardCommand) -> None:
        async with self._uow:
            dashboard = await self._get_own(cmd.dashboard_id)
            await self._ensure_free(cmd.name, dashboard.id)
            dashboard.change(name=cmd.name, description=cmd.description, content=cmd.content)
            await self._uow.dashboards.update(dashboard)
            await self._uow.commit()


class DeleteDashboardCommandHandler(_Dashboards, CommandHandler[DeleteDashboardCommand, None]):
    async def handle(self, cmd: DeleteDashboardCommand) -> None:
        async with self._uow:
            await self._uow.dashboards.delete(await self._get_own(cmd.dashboard_id))
            await self._uow.commit()


class _StoredQueries(_Dashboards):
    """What everybody may run: only queries that an administrator saved."""

    def __init__(
        self, uow: IObservabilityUnitOfWork, built_in: Sequence[Dashboard], telemetry: ITelemetry
    ) -> None:
        super().__init__(uow, built_in)
        self._telemetry = telemetry


class QueryPanelQueryHandler(_StoredQueries, QueryHandler[QueryPanelQuery, PanelDataDTO]):
    async def handle(self, query: QueryPanelQuery) -> PanelDataDTO:
        async with self._uow:
            panels = (await self._get(query.dashboard_id)).content.panels
        if query.index >= len(panels):
            raise DashboardNotFound("The dashboard has changed. Reload the page")
        return await self._telemetry.panel(panels[query.index], query.hours, query.values)


class ListValuesQueryHandler(_StoredQueries, QueryHandler[ListValuesQuery, list[str]]):
    async def handle(self, query: ListValuesQuery) -> list[str]:
        async with self._uow:
            variables = (await self._get(query.dashboard_id)).content.variables
        for variable in variables:
            if variable.name == query.variable and variable.kind is VariableKind.LABEL:
                return await self._telemetry.values(variable)
        raise DashboardNotFound("The dashboard has changed. Reload the page")


class PreviewPanelQueryHandler(QueryHandler[PreviewPanelQuery, PanelDataDTO]):
    def __init__(self, telemetry: ITelemetry) -> None:
        self._telemetry = telemetry

    async def handle(self, query: PreviewPanelQuery) -> PanelDataDTO:
        return await self._telemetry.panel(query.panel, query.hours, query.values)


class PreviewValuesQueryHandler(QueryHandler[PreviewValuesQuery, list[str]]):
    def __init__(self, telemetry: ITelemetry) -> None:
        self._telemetry = telemetry

    async def handle(self, query: PreviewValuesQuery) -> list[str]:
        return await self._telemetry.values(query.variable)
