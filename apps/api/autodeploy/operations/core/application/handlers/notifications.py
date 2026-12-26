from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.operations.core.application.commands import (
    RemoveNotificationsCommand,
    SaveNotificationsCommand,
    SendNotificationCommand,
    SendTestNotificationCommand,
)
from autodeploy.operations.core.application.exceptions import NotificationsNotSet
from autodeploy.operations.core.application.ports import IEventsUnitOfWork, INotifier
from autodeploy.operations.core.application.queries import HasNotificationsQuery
from autodeploy.operations.core.application.services import emit
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.settings import Notifications
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


class HasNotificationsQueryHandler(QueryHandler[HasNotificationsQuery, bool]):
    def __init__(self, uow: IEventsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: HasNotificationsQuery) -> bool:
        async with self._uow:
            return await self._uow.settings.get(Notifications) is not None


class SaveNotificationsCommandHandler(CommandHandler[SaveNotificationsCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: SaveNotificationsCommand) -> None:
        async with self._uow:
            await self._uow.settings.put(Notifications(webhook_url=self._cipher.encrypt(cmd.webhook_url)))
            await self._uow.commit()


class RemoveNotificationsCommandHandler(CommandHandler[RemoveNotificationsCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RemoveNotificationsCommand) -> None:
        async with self._uow:
            await self._uow.settings.delete(Notifications)
            await self._uow.commit()


class SendTestNotificationCommandHandler(CommandHandler[SendTestNotificationCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SendTestNotificationCommand) -> None:
        async with self._uow:
            if await self._uow.settings.get(Notifications) is None:
                raise NotificationsNotSet("Set a webhook URL first")
            await emit(self._uow, EventLevel.INFO, "Test notification", "Notifications work.")
            await self._uow.commit()


class SendNotificationCommandHandler(CommandHandler[SendNotificationCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork, notifier: INotifier, cipher: ICipher) -> None:
        self._uow = uow
        self._notifier = notifier
        self._cipher = cipher

    async def handle(self, cmd: SendNotificationCommand) -> None:
        async with self._uow:
            target = await self._uow.settings.get(Notifications)
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
        if target is None:
            return
        lines = [f"[{settings.platform_name}] {cmd.title}", cmd.message[:1000]]
        if cmd.link and settings.platform_domain:
            lines.append(f"https://{settings.platform_domain}{cmd.link}")
        await self._notifier.send(
            self._cipher.decrypt(target.webhook_url),
            title=cmd.title,
            message=cmd.message,
            text="\n".join(line for line in lines if line),
        )
