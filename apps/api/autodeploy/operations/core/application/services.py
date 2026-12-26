"""Raising events, also for other modules. The functions run in the caller's transaction and never commit."""

from datetime import timedelta

from autodeploy.operations.core.application.ports import IEventsUnitOfWork
from autodeploy.operations.core.domain.entities import Event
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.settings import AlertSettings
from autodeploy.shared.core.domain import clock


async def alert_settings(uow: IEventsUnitOfWork) -> AlertSettings:
    return await uow.settings.get(AlertSettings) or AlertSettings()


async def emit(
    uow: IEventsUnitOfWork,
    level: EventLevel,
    title: str,
    message: str = "",
    link: str | None = None,
    key: str | None = None,
) -> None:
    event = Event.create(level=level, title=title, message=message, link=link, key=key)
    await _notify(uow, event, event.title)
    await uow.events.add(event)


async def set_alert(
    uow: IEventsUnitOfWork,
    key: str,
    problem: str | None,
    title: str,
    link: str | None = None,
    level: EventLevel = EventLevel.ERROR,
) -> None:
    """Open the alert once when a problem appears, and close it once when it is gone."""
    event = await uow.events.get_open(key)
    if problem and event is None:
        await emit(uow, level, title, problem, link, key)
    elif event is not None and not problem:
        event.resolve()
        # Whoever was not told about the problem does not need to hear that it is gone.
        if event.notified_at and (await alert_settings(uow)).send_resolved:
            await _notify(uow, event, f"Resolved: {event.title}", "")
        await uow.events.update(event)


async def remind(uow: IEventsUnitOfWork) -> None:
    """Tell about open alerts that nobody was told about, and repeat the others."""
    settings, now = await alert_settings(uow), clock.now()
    # shortcut: only the newest 500 open alerts, page through them if a server ever has more.
    for event in await uow.events.list_newest(500, open_only=True):
        if event.notified_at is None:
            await _notify(uow, event, event.title)
        elif settings.remind_hours and now - event.notified_at >= timedelta(hours=settings.remind_hours):
            await _notify(uow, event, f"Still open: {event.title}")
        else:
            continue
        await uow.events.update(event)


async def _notify(uow: IEventsUnitOfWork, event: Event, title: str, message: str | None = None) -> None:
    now = clock.now()
    receivers = (await alert_settings(uow)).receivers(event.level, now)
    for channel in receivers:
        payload = {
            "channel": str(channel.id),
            "level": event.level.value,
            "title": title,
            "message": event.message if message is None else message,
            "link": event.link,
        }
        # One job per channel, so that a retry repeats only the one that failed.
        await uow.jobs.enqueue("notification.send", payload, max_attempts=5)
    if receivers:
        event.notified_at = now
