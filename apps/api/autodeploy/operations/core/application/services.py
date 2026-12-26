"""Raising events, also for other modules. The functions run in the caller's transaction and never commit."""

from autodeploy.operations.core.application.ports import IEventsUnitOfWork
from autodeploy.operations.core.domain.entities import Event
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.operations.core.domain.settings import Notifications


async def emit(
    uow: IEventsUnitOfWork,
    level: EventLevel,
    title: str,
    message: str = "",
    link: str | None = None,
    key: str | None = None,
) -> None:
    await uow.events.add(Event.create(level=level, title=title, message=message, link=link, key=key))
    await _notify(uow, title, message, link)


async def set_alert(
    uow: IEventsUnitOfWork, key: str, problem: str | None, title: str, link: str | None = None
) -> None:
    """Open the alert once when a problem appears, and close it once when it is gone."""
    event = await uow.events.get_open(key)
    if problem and event is None:
        await emit(uow, EventLevel.ERROR, title, problem, link, key)
    elif event is not None and not problem:
        event.resolve()
        await uow.events.update(event)
        await _notify(uow, f"Resolved: {event.title}", "", link)


async def _notify(uow: IEventsUnitOfWork, title: str, message: str, link: str | None) -> None:
    if await uow.settings.get(Notifications):
        payload = {"title": title, "message": message, "link": link}
        await uow.jobs.enqueue("notification.send", payload, max_attempts=5)
