from autodeploy.runtime.core.application.commands import ReportServerCommand
from autodeploy.runtime.core.application.ports import IServerMonitor
from autodeploy.runtime.core.application.queries import GetServerStatusQuery
from autodeploy.runtime.core.domain.settings import ServerStatus
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class GetServerStatusQueryHandler(QueryHandler[GetServerStatusQuery, ServerStatus | None]):
    def __init__(self, uow: IUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetServerStatusQuery) -> ServerStatus | None:
        async with self._uow:
            return await self._uow.settings.get(ServerStatus)


class ReportServerCommandHandler(CommandHandler[ReportServerCommand, None]):
    def __init__(self, uow: IUnitOfWork, monitor: IServerMonitor) -> None:
        self._uow = uow
        self._monitor = monitor

    async def handle(self, cmd: ReportServerCommand) -> None:
        async with self._uow:
            await self._uow.settings.put(self._monitor.read())
            await self._uow.commit()
