"""Jobs of an application: commands in containers of their own, on a schedule or started by hand."""

import asyncio
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

import structlog

from autodeploy.deployments.core.application.commands import (
    CancelJobRunCommand,
    RunJobCommand,
    ScheduleJobsCommand,
    StartJobCommand,
)
from autodeploy.deployments.core.application.exceptions import (
    DeploymentFailed,
    JobNotFound,
    JobRunning,
    NotDeployed,
)
from autodeploy.deployments.core.application.handlers.run import error_reporting
from autodeploy.deployments.core.application.ports import IDeploymentsUnitOfWork
from autodeploy.deployments.core.application.queries import (
    GetJobRunQuery,
    JobDTO,
    JobRunDTO,
    ListJobRunsQuery,
    ListJobsQuery,
)
from autodeploy.deployments.core.domain.entities import JobRun
from autodeploy.deployments.core.domain.enums import RunStatus
from autodeploy.deployments.core.domain.settings import JobClock
from autodeploy.operations.core.application.services import set_alert
from autodeploy.projects.core.application.services import get_application
from autodeploy.projects.core.domain.entities import Application
from autodeploy.projects.core.domain.schedule import Schedule
from autodeploy.projects.core.domain.value_objects import AppJob
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.application.services import linked_variables
from autodeploy.runtime.core.application.pause import job_starts
from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.shared.core.application.exceptions import ApplicationError
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain import clock

log = structlog.get_logger("autodeploy.jobs")

KEEP_RUNS = 20
MAX_LINES = 2000
MAX_OUTPUT = 100_000
CATCH_UP = timedelta(hours=1)  # what was missed longer ago is skipped


def _alert_key(application: Application, name: str) -> str:
    return f"job:{application.id}:{name}"


async def _start(
    uow: IDeploymentsUnitOfWork, application: Application, job: AppJob, created_by: str | None
) -> JobRun:
    run = JobRun.create(application.id, job, created_by)
    await uow.job_runs.add(run)
    job_id = await uow.jobs.enqueue("job.run", {"run_id": str(run.id)}, lane="job", max_attempts=5)
    run.assign_job(job_id)
    await uow.job_runs.update(run)
    return run


async def _record(uow: IDeploymentsUnitOfWork, run: JobRun) -> None:
    """Save the end of a run."""
    application = await uow.applications.get(run.application_id)
    if application is None:
        return
    await uow.job_runs.update(run)
    await uow.job_runs.prune(run.application_id, run.name, KEEP_RUNS)
    # Whoever starts a job by hand is looking at it.
    if run.created_by is None or run.status is RunStatus.SUCCEEDED:
        await set_alert(
            uow,
            _alert_key(application, run.name),
            run.error,
            f"Job {run.name} of {application.label} failed",
            f"/applications/{application.id}",
        )


async def _get_run(uow: IDeploymentsUnitOfWork, query: GetJobRunQuery | CancelJobRunCommand) -> JobRun:
    run = await uow.job_runs.get(query.run_id)
    if run is None:
        raise JobNotFound("This run does not exist")
    return run


class ListJobsQueryHandler(QueryHandler[ListJobsQuery, list[JobDTO]]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListJobsQuery) -> list[JobDTO]:
        async with self._uow:
            application = await get_application(self._uow, query.application_id)
            runs = await self._uow.job_runs.get_newest(application.id)
        now = clock.now()
        return [
            JobDTO(
                name=job.name,
                command=job.command,
                schedule=job.schedule,
                timeout_minutes=job.timeout_minutes,
                next_run=Schedule.parse(job.schedule).next_after(now)
                if job.schedule and not application.environment.is_preview
                else None,
                last_run=JobRunDTO.from_entity(runs[job.name]) if job.name in runs else None,
            )
            for job in application.config.jobs
        ]


class ListJobRunsQueryHandler(QueryHandler[ListJobRunsQuery, list[JobRunDTO]]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListJobRunsQuery) -> list[JobRunDTO]:
        async with self._uow:
            found = await self._uow.job_runs.list_newest(query.application_id, query.name, KEEP_RUNS)
        return [JobRunDTO.from_entity(run) for run in found]


class GetJobRunQueryHandler(QueryHandler[GetJobRunQuery, JobRunDTO]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetJobRunQuery) -> JobRunDTO:
        async with self._uow:
            return JobRunDTO.from_entity(await _get_run(self._uow, query))


class StartJobCommandHandler(CommandHandler[StartJobCommand, JobRunDTO]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: StartJobCommand) -> JobRunDTO:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            job = application.config.job(cmd.name)
            if job is None:
                raise JobNotFound(f"{application.name} has no job named {cmd.name}")
            if await self._uow.deployments.get_active(application.id) is None:
                raise NotDeployed("Deploy the application first: a job runs in its image")
            if await self._uow.job_runs.is_running(application.id, job.name):
                raise JobRunning(f"{job.name} is still running")
            run = await _start(self._uow, application, job, cmd.created_by)
            await self._uow.commit()
        return JobRunDTO.from_entity(run)


class CancelJobRunCommandHandler(CommandHandler[CancelJobRunCommand, None]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CancelJobRunCommand) -> None:
        async with self._uow:
            run = await _get_run(self._uow, cmd)
            run.ensure_in_progress()
            if not await self._uow.jobs.cancel(run.job_id):  # else the worker reports the end itself
                run.finish(RunStatus.CANCELLED)
                await self._uow.job_runs.update(run)
            await self._uow.commit()


class ScheduleJobsCommandHandler(CommandHandler[ScheduleJobsCommand, None]):
    """Worker only. Starts what became due since the last time."""

    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: ScheduleJobsCommand) -> None:
        now = clock.now().replace(second=0, microsecond=0)
        async with self._uow:
            followed = await self._uow.settings.get(JobClock)
            since = max(followed.checked_at, now - CATCH_UP) if followed else now - timedelta(minutes=1)
            if since >= now:
                return
            for run in await self._uow.job_runs.list_lost():  # or the job would never start again
                run.finish(RunStatus.FAILED, error="The worker stopped before it could record the end")
                await _record(self._uow, run)
            known: set[str] = set()
            for application in await self._uow.applications.list_all():
                known |= {_alert_key(application, job.name) for job in application.config.jobs}
                for job in application.config.jobs:
                    if await self._is_due(application, job, since, now):
                        await _start(self._uow, application, job, None)
            for key in await self._uow.events.list_open_keys("job:") - known:  # the job was removed
                await set_alert(self._uow, key, None, "")
            await self._uow.settings.put(JobClock(checked_at=now))
            await self._uow.commit()

    async def _is_due(self, application: Application, job: AppJob, since: datetime, now: datetime) -> bool:
        if application.stopped or application.deleting or application.environment.is_preview:
            return False
        if job.schedule is None or not Schedule.parse(job.schedule).is_due(since, now):
            return False
        if await self._uow.job_runs.is_running(application.id, job.name):
            log.warning("job skipped, the last run has not ended", app=application.label, job=job.name)
            return False
        return await self._uow.deployments.get_active(application.id) is not None


class RunJobCommandHandler(CommandHandler[RunJobCommand, None]):
    """Worker only. The container outlives a restart of the worker, which then goes on waiting for it."""

    def __init__(
        self, uow: IDeploymentsUnitOfWork, engine: IContainerEngine, providers: Providers, cipher: ICipher
    ) -> None:
        self._uow = uow
        self._engine = engine
        self._providers = providers
        self._cipher = cipher

    async def handle(self, cmd: RunJobCommand) -> None:
        async with self._uow:
            run = await self._uow.job_runs.get(cmd.run_id)
        if run is None or not run.status.in_progress:
            return
        secrets: list[str] = []
        try:
            await self._run(run, secrets)
        except asyncio.CancelledError:
            async with self._uow:
                cancelled = await self._uow.jobs.is_cancel_requested(cmd.job_id)
            if cancelled and run.status.in_progress:
                await self._finish(run, RunStatus.CANCELLED, secrets, None, None)
            raise

    async def _run(self, run: JobRun, secrets: list[str]) -> None:
        exit_code, error, status = None, None, RunStatus.FAILED
        try:
            network = await self._prepare(run, secrets)
            exit_code, error = await self._wait(run, network)
            if exit_code == 0 and error is None:
                status = RunStatus.SUCCEEDED
        except Exception as problem:
            if not isinstance(problem, ApplicationError):
                log.exception("job failed", run_id=str(run.id))
            error = str(problem) or type(problem).__name__
        await self._finish(run, status, secrets, exit_code, error)

    async def _prepare(self, run: JobRun, secrets: list[str]) -> str:
        """Start the container, unless that happened already. Returns its network."""
        async with self._uow:
            active = await self._uow.deployments.get_active(run.application_id)
            if active is None or not active.image:
                raise NotDeployed("The application is not deployed")
            provided = await linked_variables(self._uow, self._providers, self._cipher, run.application_id)
        snapshot: dict[str, dict[str, Any]] = self._cipher.decrypt_json(active.variables)
        secrets += [item["value"] for item in snapshot.values() if item["secret"]]
        for value in provided.values():
            secrets += [value, urlsplit(value).password or ""]
        network = active.application.environment.network
        if run.started_at is None:
            own = {**provided, **{name: item["value"] for name, item in snapshot.items()}}
            variables = {**error_reporting(self._cipher, active, own), **own}
            async with job_starts[run.application_id]:
                await self._engine.remove(run.container)  # left by an interrupted attempt
                await self._engine.create_job(run.container, active, active.image, variables, run.command)
                await self._engine.start(run.container)
                async with self._uow:
                    run.start()
                    await self._uow.job_runs.update(run)
                    await self._uow.commit()
        return network

    async def _wait(self, run: JobRun, network: str) -> tuple[int | None, str | None]:
        assert run.started_at
        end = run.started_at + timedelta(minutes=run.timeout_minutes)
        while True:
            try:
                state = await self._engine.health(run.container, network)
            except Exception as problem:  # Docker may be restarting, and the job may still run
                if clock.now() >= end:
                    raise
                log.warning("cannot ask for the state of a job", run_id=str(run.id), error=str(problem))
                await asyncio.sleep(5)
                continue
            if state is None:
                raise DeploymentFailed("The container disappeared")
            if not state.is_running:
                code = state.exit_code
                return code, None if code == 0 else f"The command ended with code {code}"
            if clock.now() >= end:
                await self._engine.stop(run.container)
                return None, f"Stopped: it may take {run.timeout_minutes} min"
            await asyncio.sleep(1)

    async def _finish(
        self, run: JobRun, status: RunStatus, secrets: list[str], exit_code: int | None, error: str | None
    ) -> None:
        output = ""
        try:
            if await self._engine.exists(run.container):
                await self._engine.stop(run.container)
                output = "\n".join(await self._engine.logs(run.container, MAX_LINES))
                await self._engine.remove(run.container)
        except Exception as problem:
            # shortcut: the container stays, and may still run, until the application is deleted. Look for
            # such containers when that adds up.
            log.exception("could not read or remove the container of a job", run_id=str(run.id))
            output = output or f"The output could not be read: {problem}"
        # Short values ("1", "true") would mask ordinary text. Longest first, for secrets inside secrets.
        for secret in sorted((item for item in secrets if len(item) >= 6), key=len, reverse=True):
            output = output.replace(secret, "***")
        async with self._uow:
            run.finish(
                status, output=output.replace("\0", "")[-MAX_OUTPUT:], exit_code=exit_code, error=error
            )
            await _record(self._uow, run)
            await self._uow.commit()
