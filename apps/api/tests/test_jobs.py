import asyncio
from collections.abc import AsyncIterator

import pytest

from autodeploy.shared.infrastructure import jobs
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.jobs import JobContext, JobORM, SAJobQueue, Worker
from tests.helpers import drain

events: list[str] = []


@pytest.fixture(autouse=True)
async def handlers(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    events.clear()

    async def slow(ctx: JobContext) -> None:
        events.append(f"start {ctx.payload['n']}")
        await asyncio.sleep(ctx.payload.get("seconds", 0.05))
        events.append(f"end {ctx.payload['n']}")

    async def broken(ctx: JobContext) -> None:
        raise ValueError("boom")

    monkeypatch.setattr(jobs, "_handlers", {"slow": slow, "broken": broken})
    yield


async def test_same_key_never_overlaps() -> None:
    async with session_scope() as session:
        for n in (1, 2):
            await SAJobQueue(session).enqueue("slow", {"n": n}, key="app:1")
    await drain(Worker())
    assert events == ["start 1", "end 1", "start 2", "end 2"]


async def test_lane_limits_concurrency() -> None:
    async with session_scope() as session:
        for n in (1, 2):
            await SAJobQueue(session).enqueue("slow", {"n": n}, lane="build")
    worker = Worker({"default": 4, "build": 1})
    await worker.tick()
    assert len(worker.running) == 1
    await drain(worker)


async def test_failure_retries_then_fails() -> None:
    async with session_scope() as session:
        job_id = await SAJobQueue(session).enqueue("broken", max_attempts=2)
    await drain(Worker())
    async with session_scope() as session:
        row = await session.get_one(JobORM, job_id)
        assert (row.status, row.attempts) == ("queued", 1)
        row.run_at = row.created_at
    await drain(Worker())
    async with session_scope() as session:
        row = await session.get_one(JobORM, job_id)
        assert (row.status, row.error) == ("failed", "ValueError: boom")


async def test_cancel_and_restart() -> None:
    async with session_scope() as session:
        job_id = await SAJobQueue(session).enqueue("slow", {"n": 1, "seconds": 30})
    worker = Worker()
    await worker.tick()
    await asyncio.sleep(0)
    async with session_scope() as session:
        (await session.get_one(JobORM, job_id)).cancel_requested = True
    await drain(worker)
    async with session_scope() as session:
        row = await session.get_one(JobORM, job_id)
        assert row.status == "cancelled"
        # A worker that died leaves "running"; the next one picks the job up again.
        row.status, row.cancel_requested, row.payload = "running", False, {"n": 2}
    second = Worker()
    running = asyncio.create_task(second.run())
    async with asyncio.timeout(5):
        while "end 2" not in events:
            await asyncio.sleep(0.05)
    second.stopping.set()
    await running
