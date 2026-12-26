from autodeploy.identity.core.application.commands import SaveSettingsCommand
from autodeploy.identity.core.application.queries import GetSettingsQuery
from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class GetSettingsQueryHandler(QueryHandler[GetSettingsQuery, PlatformSettings]):
    def __init__(self, uow: IUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetSettingsQuery) -> PlatformSettings:
        async with self._uow:
            return await self._uow.settings.get(PlatformSettings) or PlatformSettings()


class SaveSettingsCommandHandler(CommandHandler[SaveSettingsCommand, None]):
    def __init__(self, uow: IUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SaveSettingsCommand) -> None:
        async with self._uow:
            await self._uow.settings.put(cmd.settings)
            await self._uow.commit()
