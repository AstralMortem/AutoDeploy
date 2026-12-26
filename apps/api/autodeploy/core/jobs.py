"""Persistent job queue on Postgres. See docs/adr.md, decision 1."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import Index, String, Text, exists, select, text, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession
from sqlalchemy.orm import Mapped, aliased, mapped_column

from autodeploy.core.db import Entity, get_engine, session_scope, utcnow

log = structlog.get_logger("autodeploy.jobs")

ADVISORY_LOCK = 0x4155544F  # one worker per installation


class Job(Entity):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_open", "status", "run_at", postgresql_where=text("status IN ('queued', 'running')")),
    )

    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # Jobs sharing a key never run at the same time.
    key: Mapped[str | None] = mapped_column(String(128))
    lane: Mapped[str] = mapped_column(String(16), default="default")
    priority: Mapped[int] = mapped_column(default=0)
    # queued -> running -> done | failed | cancelled
    status: Mapped[str] = mapped_column(String(16), default="queued")
    run_at: Mapped[datetime] = mapped_column(default=utcnow)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=1)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    result: Mapped[dict[str, Any] | None]
    error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None]


@dataclass(frozen=True)
class JobContext:
    id: UUID
    payload: dict[str, Any]
    attempt: int


Handler = Callable[[JobContext], Awaitable[dict[str, Any] | None]]
_handlers: dict[str, Handler] = {}
_periodic: list[tuple[float, Callable[[], Awaitable[None]]]] = []


def job(kind: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        _handlers[kind] = handler
        return handler

    return register


def periodic(seconds: float) -> Callable[[Callable[[], Awaitable[None]]], Callable[[], Awaitable[None]]]:
    def register(task: Callable[[], Awaitable[None]]) -> Callable[[], Awaitable[None]]:
        _periodic.append((seconds, task))
        return task

    return register


async def enqueue(
    session: AsyncSession,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    key: str | None = None,
    lane: str = "default",
    priority: int = 0,
    max_attempts: int = 1,
) -> Job:
    """Add a job in the caller's transaction: it exists only if that transaction commits."""
    row = Job(
        kind=kind, payload=payload or {}, key=key, lane=lane, priority=priority, max_attempts=max_attempts
    )
    session.add(row)
    await session.flush()
    return row


async def run_and_wait(kind: str, payload: dict[str, Any], seconds: float = 10) -> dict[str, Any]:
    """Ask the worker for something only it can do, and wait for the answer."""
    async with session_scope() as session:
        job_id = (await enqueue(session, kind, payload, priority=100)).id
    async with asyncio.timeout(seconds):
        while True:
            await asyncio.sleep(0.25)
            async with session_scope() as session:
                row = await session.get_one(Job, job_id)
                if row.status == "done":
                    return row.result or {}
                if row.status in ("failed", "cancelled"):
                    raise RuntimeError(row.error or row.status)


class Worker:
    def __init__(self, lanes: dict[str, int] | None = None) -> None:
        self.lanes = lanes or {"default": 8, "build": 1}
        self.running: dict[UUID, tuple[str, asyncio.Task[None]]] = {}
        self.cancelled: set[UUID] = set()
        self.stopping = asyncio.Event()

    async def run(self) -> None:
        async with get_engine().connect() as lock:
            await self._lock(lock)
            async with session_scope() as session:
                # Only this process runs jobs, so anything still "running" belongs to a dead worker.
                await session.execute(update(Job).where(Job.status == "running").values(status="queued"))
            loops = [asyncio.create_task(self._loop(every, task)) for every, task in _periodic]
            log.info("worker started", handlers=len(_handlers), periodic=len(loops))
            try:
                while not self.stopping.is_set():
                    await lock.execute(text("SELECT 1"))  # losing the lock connection must stop this worker
                    await lock.commit()
                    await self.tick()
                    # shortcut: polls once a second; use LISTEN/NOTIFY if that query ever matters.
                    try:
                        await asyncio.wait_for(self.stopping.wait(), 1)
                    except TimeoutError:
                        pass
            finally:
                tasks = [*loops, *(task for _, task in self.running.values())]
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _lock(self, connection: AsyncConnection) -> None:
        while not await connection.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": ADVISORY_LOCK}):
            log.info("another worker is active, waiting")
            await asyncio.sleep(5)
        await connection.commit()

    async def tick(self) -> None:
        """Deliver cancellations, then start every job that has a free slot."""
        async with session_scope() as session:
            cancelled = await session.scalars(
                select(Job.id).where(Job.status == "running", Job.cancel_requested)
            )
            for job_id in cancelled:
                if job_id in self.running and job_id not in self.cancelled:
                    self.cancelled.add(job_id)
                    self.running[job_id][1].cancel()
        while row := await self._claim():
            task = asyncio.create_task(self._execute(row))
            self.running[row.id] = (row.lane, task)

    async def _claim(self) -> Job | None:
        used = [lane for lane, _ in self.running.values()]
        free = [lane for lane, slots in self.lanes.items() if used.count(lane) < slots]
        busy = aliased(Job)
        async with session_scope() as session:
            row = await session.scalar(
                select(Job)
                .where(
                    Job.status == "queued",
                    Job.run_at <= utcnow(),
                    Job.lane.in_(free),
                    ~exists().where(busy.status == "running", busy.key == Job.key),
                )
                .order_by(Job.priority.desc(), Job.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if row is not None:
                row.status = "running"
                row.attempts += 1
            return row

    async def _execute(self, row: Job) -> None:
        logger = log.bind(job_id=str(row.id), kind=row.kind, attempt=row.attempts)
        values: dict[str, Any]
        try:
            result = await _handlers[row.kind](JobContext(row.id, row.payload, row.attempts))
            values = {"status": "done", "result": result, "error": None, "finished_at": utcnow()}
        except asyncio.CancelledError:
            if row.id not in self.cancelled:
                self.running.pop(row.id, None)
                raise  # shutting down: the job stays "running" and the next worker requeues it
            values = {"status": "cancelled", "finished_at": utcnow()}
        except Exception as error:
            logger.exception("job failed")
            values = {"error": f"{type(error).__name__}: {error}"[:4000]}
            if row.attempts < row.max_attempts:
                delay = timedelta(seconds=10 * 2 ** (row.attempts - 1))
                values |= {"status": "queued", "run_at": utcnow() + delay}
            else:
                values |= {"status": "failed", "finished_at": utcnow()}
        async with session_scope() as session:
            await session.execute(update(Job).where(Job.id == row.id).values(**values))
        self.running.pop(row.id, None)
        self.cancelled.discard(row.id)

    async def _loop(self, every: float, task: Callable[[], Awaitable[None]]) -> None:
        while True:
            try:
                await task()
            except Exception:
                log.exception("periodic task failed", task=task.__name__)
            await asyncio.sleep(every)
