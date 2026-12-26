from dataclasses import replace
from uuid import uuid7

from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.operations.core.application.commands import (
    DeleteChannelCommand,
    SaveAlertPolicyCommand,
    SaveChannelCommand,
    SendNotificationCommand,
    TestChannelCommand,
)
from autodeploy.operations.core.application.exceptions import ChannelNeedsSecret, ChannelNotFound
from autodeploy.operations.core.application.ports import IEventsUnitOfWork, INotifier
from autodeploy.operations.core.application.queries import GetAlertSettingsQuery
from autodeploy.operations.core.application.services import alert_settings
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.ids import ChannelID
from autodeploy.operations.core.domain.settings import AlertSettings, Channel
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


def _get(settings: AlertSettings, id: ChannelID) -> Channel:
    if channel := settings.channel(id.value):
        return channel
    raise ChannelNotFound("Channel not found")


class GetAlertSettingsQueryHandler(QueryHandler[GetAlertSettingsQuery, AlertSettings]):
    def __init__(self, uow: IEventsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetAlertSettingsQuery) -> AlertSettings:
        async with self._uow:
            return await alert_settings(self._uow)


class SaveAlertPolicyCommandHandler(CommandHandler[SaveAlertPolicyCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SaveAlertPolicyCommand) -> None:
        async with self._uow:
            settings = replace(
                await alert_settings(self._uow),
                paused_until=cmd.paused_until,
                remind_hours=cmd.remind_hours,
                send_resolved=cmd.send_resolved,
                new_errors=cmd.new_errors,
                disk_percent=cmd.disk_percent,
            )
            await self._uow.settings.put(settings)
            await self._uow.commit()


class SaveChannelCommandHandler(CommandHandler[SaveChannelCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: SaveChannelCommand) -> None:
        async with self._uow:
            settings = await alert_settings(self._uow)
            old = _get(settings, cmd.channel_id) if cmd.channel_id else None
            if cmd.secret:
                secret = self._cipher.encrypt(cmd.secret)
            elif old and old.kind is cmd.kind:
                secret = old.secret
            else:
                raise ChannelNeedsSecret("Enter the URL of the webhook, or the token of the bot")
            channel = Channel(
                id=old.id if old else uuid7(),
                name=cmd.name,
                kind=cmd.kind,
                secret=secret,
                chat_id=cmd.chat_id,
                min_level=cmd.min_level,
            )
            if old:
                channels = [channel if item.id == old.id else item for item in settings.channels]
            else:
                channels = [*settings.channels, channel]
            await self._uow.settings.put(replace(settings, channels=channels))
            await self._uow.commit()


class DeleteChannelCommandHandler(CommandHandler[DeleteChannelCommand, None]):
    def __init__(self, uow: IEventsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteChannelCommand) -> None:
        async with self._uow:
            settings = await alert_settings(self._uow)
            removed = _get(settings, cmd.channel_id)
            channels = [channel for channel in settings.channels if channel.id != removed.id]
            await self._uow.settings.put(replace(settings, channels=channels))
            await self._uow.commit()


class _Sender:
    def __init__(self, uow: IEventsUnitOfWork, notifier: INotifier, cipher: ICipher) -> None:
        self._uow = uow
        self._notifier = notifier
        self._cipher = cipher

    async def _send(self, channel: Channel, title: str, message: str, link: str | None) -> None:
        async with self._uow:
            platform = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
        lines = [f"[{platform.platform_name}] {title}", message[:1000]]
        if link and platform.platform_domain:
            lines.append(f"https://{platform.platform_domain}{link}")
        text = "\n".join(line for line in lines if line)
        await self._notifier.send(
            channel, self._cipher.decrypt(channel.secret), title=title, message=message, text=text
        )


class TestChannelCommandHandler(_Sender, CommandHandler[TestChannelCommand, None]):
    """Sends at once instead of through the queue, so that the administrator sees what is wrong."""

    async def handle(self, cmd: TestChannelCommand) -> None:
        async with self._uow:
            channel = _get(await alert_settings(self._uow), cmd.channel_id)
        await self._send(channel, "Test notification", "Notifications work.", "/alerts")


class SendNotificationCommandHandler(_Sender, CommandHandler[SendNotificationCommand, None]):
    async def handle(self, cmd: SendNotificationCommand) -> None:
        async with self._uow:
            channel = (await alert_settings(self._uow)).channel(cmd.channel_id.value)
        if channel is None:  # removed since
            return
        icon = {EventLevel.WARNING: "\u26a0\ufe0f ", EventLevel.ERROR: "\U0001f6a8 "}.get(cmd.level, "")
        if cmd.title.startswith("Resolved: "):
            icon = "\u2705 "
        await self._send(channel, f"{icon}{cmd.title}", cmd.message, cmd.link)
