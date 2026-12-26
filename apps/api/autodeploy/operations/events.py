from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.db import utcnow
from autodeploy.core.jobs import enqueue
from autodeploy.identity.settings import load
from autodeploy.operations.models import Event


class Notifications(BaseModel):
    """Stored in settings under "notifications"."""

    webhook_url: str  # encrypted: such URLs contain a token


async def emit(
    session: AsyncSession,
    level: str,
    title: str,
    message: str = "",
    link: str | None = None,
    key: str | None = None,
) -> None:
    session.add(Event(level=level, title=title[:200], message=message, link=link, key=key))
    await _send(session, title, message, link)


async def set_alert(
    session: AsyncSession, key: str, problem: str | None, title: str, link: str | None = None
) -> None:
    """Open the alert once when a problem appears, and close it once when it is gone."""
    event = await session.scalar(select(Event).where(Event.key == key, Event.resolved_at.is_(None)))
    if problem and event is None:
        await emit(session, "error", title, problem, link, key)
    elif event is not None and not problem:
        event.resolved_at = utcnow()
        await _send(session, f"Resolved: {event.title}", "", link)


async def _send(session: AsyncSession, title: str, message: str, link: str | None) -> None:
    if await load(session, "notifications", Notifications):
        payload = {"title": title, "message": message, "link": link}
        await enqueue(session, "notification.send", payload, max_attempts=5)
