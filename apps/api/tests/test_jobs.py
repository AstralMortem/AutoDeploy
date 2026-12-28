"""Scheduled jobs of applications."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import update

from autodeploy.deployments.core.application.handlers import jobs as handlers
from autodeploy.deployments.infrastructure.orm import DeploymentORM, JobRunORM
from autodeploy.deployments.presentation.jobs import schedule_jobs
from autodeploy.operations.core.application.handlers.backups import paused
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.projects.core.domain.schedule import Schedule
from autodeploy.runtime.core.domain.labels import JOB_LABEL
from autodeploy.runtime.infrastructure.docker import DockerEngine
from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.jobs import JobORM, Worker
from tests.helpers import deploy, drain, make_app


@pytest.mark.parametrize(
    ("text", "after", "expected"),
    [
        ("0 3 * * *", "2026-01-01 03:00", "2026-01-02 03:00"),
        ("*/15 * * * *", "2026-01-01 10:14", "2026-01-01 10:15"),
        ("5/20 * * * *", "2026-01-01 10:26", "2026-01-01 10:45"),
        ("0 9-17/4 * * mon-fri", "2026-01-02 17:00", "2026-01-05 09:00"),
        ("30 8 1,15 jan,Jul *", "2026-01-15 08:30", "2026-07-01 08:30"),
        ("0 0 * * 7", "2026-01-01 00:00", "2026-01-04 00:00"),
        ("0 0 13 * 5", "2026-01-03 00:00", "2026-01-09 00:00"),  # either of the two
        ("0 0 29 2 *", "2026-01-01 00:00", "2028-02-29 00:00"),
        ("0 0 31 2 *", "2026-01-01 00:00", None),
        ("@daily", "2026-12-31 23:59", "2027-01-01 00:00"),
    ],
)
def test_schedules(text: str, after: str, expected: str | None) -> None:
    def parse(value: str) -> datetime:
        return datetime.fromisoformat(value).replace(tzinfo=UTC)

    assert Schedule.parse(text).next_after(parse(after)) == (parse(expected) if expected else None)


@pytest.mark.parametrize(
    "text",
    ["", "* * * *", "60 * * * *", "* * 0 * *", "*/0 * * * *", "5-1 * * * *", "a * * * *", "1,,2 * * * *"],
)
async def test_bad_schedules_are_refused(client: httpx.AsyncClient, text: str) -> None:
    with pytest.raises(ValueError):
        Schedule.parse(text)
    app = await make_app(client)
    job = {"name": "clean", "command": "true", "schedule": text}
    response = await client.patch(f"/api/v1/applications/{app['id']}", json={"jobs": [job]})
    assert response.status_code == 400, response.text


async def test_schedule_starts_each_run_once(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = [
        {"name": "often", "command": "true", "schedule": "*/10 * * * *"},
        {"name": "by-hand", "command": "true"},
    ]
    app = await make_app(client, jobs=jobs)
    url = f"/api/v1/applications/{app['id']}"

    async def runs() -> int:
        return len((await client.get(f"{url}/jobs/often/runs")).json())

    now = datetime(2026, 5, 5, 11, 59, 40, tzinfo=UTC)
    monkeypatch.setattr(handlers.clock, "now", lambda: now)
    assert (await client.post(f"{url}/jobs/by-hand/runs")).status_code == 409  # not deployed
    await schedule_jobs()
    now += timedelta(minutes=1)
    await schedule_jobs()
    assert await runs() == 0
    async with session_scope() as session:
        deployment = DeploymentORM(
            application_id=UUID(app["id"]), status="active", trigger="manual", created_by="a", image="nginx",
            config={"image": "nginx"}, variables=get_cipher().encrypt_json({}),
        )  # fmt: skip
        session.add(deployment)
    now += timedelta(minutes=10)
    await schedule_jobs()
    await schedule_jobs()
    assert await runs() == 1
    now += timedelta(minutes=10)
    await schedule_jobs()
    assert await runs() == 1  # the first has not ended
    assert (await client.post(f"{url}/jobs/often/runs")).status_code == 409
    (run,) = (await client.get(f"{url}/jobs/often/runs")).json()
    assert (await client.post(f"/api/v1/job-runs/{run['id']}/cancel")).status_code == 202
    assert (await client.post(f"/api/v1/job-runs/{run['id']}/cancel")).status_code == 409
    now += timedelta(minutes=25)  # the worker was away: one run makes up for all of them
    await schedule_jobs()
    assert await runs() == 2
    found = (await client.get(f"{url}/jobs")).json()
    assert [(job["name"], job["next_run"]) for job in found] == [
        ("often", "2026-05-05T12:50:00Z"), ("by-hand", None)]  # fmt: skip
    assert found[0]["last_run"]["status"] == "queued" and found[0]["last_run"]["created_by"] is None
    assert (await client.post(f"{url}/jobs/missing/runs")).status_code == 404


@pytest.mark.docker
async def test_job_containers(
    client: httpx.AsyncClient, docker: DockerEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = [
        {"name": "good", "command": "echo token=$API_TOKEN in $(hostname) on $PORT", "schedule": "* * * * *"},
        {"name": "bad", "command": "echo oh no >&2; exit 4", "schedule": "* * * * *"},
        {"name": "slow", "command": "sleep 300", "timeout_minutes": 1},
    ]
    app = await make_app(client, jobs=jobs, memory_mb=64)
    url = f"/api/v1/applications/{app['id']}"
    await client.put(f"{url}/variables", json=[{"name": "API_TOKEN", "value": "super-secret-value"}])
    assert (await deploy(client, app["id"]))["status"] == "active"

    async def last(name: str) -> dict[str, Any]:
        newest = (await client.get(f"{url}/jobs/{name}/runs")).json()[0]
        result: dict[str, Any] = (await client.get(f"/api/v1/job-runs/{newest['id']}")).json()
        return result

    await schedule_jobs()
    await drain()
    good, bad = await last("good"), await last("bad")
    assert (good["status"], good["exit_code"]) == ("succeeded", 0)
    assert "token=*** in " in good["output"] and good["output"].endswith("on 80")
    assert (bad["status"], bad["exit_code"], bad["error"]) == ("failed", 4, "The command ended with code 4")
    assert "oh no" in bad["output"]
    (alert,) = (await client.get("/api/v1/events", params={"open_only": True})).json()
    assert alert["title"].startswith("Job bad of web")
    assert await docker.containers(f"{JOB_LABEL}={app['id']}") == []
    # Removing the job ends its alert.
    await client.patch(url, json={"jobs": [jobs[0], jobs[2]]})
    now = clock.now() + timedelta(minutes=1)
    with monkeypatch.context() as patch:
        patch.setattr(handlers.clock, "now", lambda: now)
        await schedule_jobs()
    assert (await client.get("/api/v1/events", params={"open_only": True})).json() == []
    await drain()

    async def until_started() -> str:
        for _ in range(100):
            await worker.tick()
            if (await last("slow"))["started_at"]:
                (container,) = await docker.containers(f"{JOB_LABEL}={app['id']}")
                return str(container["Id"])
            await asyncio.sleep(0.1)
        raise AssertionError("the job did not start")

    async def stop(worker: Worker) -> None:
        tasks = [task for _, task in worker.running.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # A restart of the worker neither ends the job nor starts it twice.
    worker = Worker()
    await client.post(f"{url}/jobs/slow/runs")
    container = await until_started()
    await stop(worker)
    async with session_scope() as session:
        await session.execute(update(JobORM).where(JobORM.status == "running").values(status="queued"))
    worker = Worker()
    assert await until_started() == container
    run = await last("slow")
    assert (await client.post(f"/api/v1/job-runs/{run['id']}/cancel")).status_code == 202
    await drain(worker)
    assert (await last("slow"))["status"] == "cancelled"
    assert await docker.containers(f"{JOB_LABEL}={app['id']}") == []

    await client.post(f"{url}/jobs/slow/runs")
    await until_started()
    later = clock.now() + timedelta(minutes=2)
    with monkeypatch.context() as patch:
        patch.setattr(handlers.clock, "now", lambda: later)
        await drain(worker)
    run = await last("slow")
    assert (run["status"], run["error"]) == ("failed", "Stopped: it may take 1 min")

    # Nothing writes while a database or volume is replaced: a running job ends, and a new one waits.
    await client.post(f"{url}/jobs/slow/runs")
    await until_started()
    async with paused(docker, {ApplicationID(UUID(app["id"]))}):
        await drain(worker)
        assert (await last("slow"))["status"] == "failed"
        await client.post(f"{url}/jobs/slow/runs")
        for _ in range(5):
            await worker.tick()
            await asyncio.sleep(0.1)
        assert await docker.containers(f"{JOB_LABEL}={app['id']}") == []
    await until_started()
    run = await last("slow")

    # Docker is away for a moment, and then for good.
    async def away(*_: Any) -> None:
        raise ConnectionError("Docker is away")

    with monkeypatch.context() as patch:
        patch.setattr(DockerEngine, "health", away)
        await asyncio.sleep(1.5)
        assert (await last("slow"))["status"] == "running"
        patch.setattr(DockerEngine, "exists", away)
        later = clock.now() + timedelta(minutes=2)
        patch.setattr(handlers.clock, "now", lambda: later)
        await drain(worker)
        run = await last("slow")
        assert (run["status"], run["error"]) == ("failed", "Docker is away")
        assert "could not be read" in run["output"]
    for left in await docker.job_containers(ApplicationID(UUID(app["id"]))):
        await docker.remove(left)

    # It does not outlive its application.
    await client.post(f"{url}/jobs/slow/runs")
    await until_started()
    await client.delete(url)
    await drain(worker)
    assert await docker.containers(f"{JOB_LABEL}={app['id']}") == []


async def test_lost_runs_end(client: httpx.AsyncClient) -> None:
    app = await make_app(client, jobs=[{"name": "often", "command": "true", "schedule": "0 0 1 1 *"}])
    async with session_scope() as session:
        job = JobORM(kind="job.run", status="failed")
        session.add(job)
        await session.flush()
        session.add(
            JobRunORM(
                application_id=UUID(app["id"]), name="often", command="true", timeout_minutes=1,
                status="running", job_id=job.id, output="",
            )
        )  # fmt: skip
    await schedule_jobs()
    (found,) = (await client.get(f"/api/v1/applications/{app['id']}/jobs/often/runs")).json()
    assert found["status"] == "failed"
    (alert,) = (await client.get("/api/v1/events", params={"open_only": True})).json()
    assert alert["title"].startswith("Job often of web")
