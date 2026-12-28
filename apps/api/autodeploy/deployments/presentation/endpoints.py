import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse

from autodeploy.deployments.core.application.commands import (
    CancelDeploymentCommand,
    CancelJobRunCommand,
    DeployCommand,
    RollBackCommand,
    StartJobCommand,
)
from autodeploy.deployments.core.application.exceptions import DeploymentNotFound
from autodeploy.deployments.core.application.handlers.deployments import GetDeploymentProgressQueryHandler
from autodeploy.deployments.core.application.queries import (
    GetDeploymentProgressQuery,
    GetDeploymentQuery,
    GetJobRunQuery,
    ListDeploymentsQuery,
    ListJobRunsQuery,
    ListJobsQuery,
)
from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.deployments.presentation import providers
from autodeploy.deployments.presentation.schemas import (
    DeployIn,
    DeploymentLog,
    DeploymentOut,
    JobOut,
    JobRunOut,
    JobRunSummary,
)
from autodeploy.identity.presentation.security import CurrentAccess, CurrentUser, current_user
from autodeploy.projects.core.domain.ids import ApplicationID

router = APIRouter(tags=["deployments"], dependencies=[Depends(current_user)])


@router.get("/deployments")
async def list_deployments(
    handler: providers.ListDeployments,
    access: CurrentAccess,
    application_id: UUID | None = None,
    before: UUID | None = None,
    limit: int = 30,
) -> list[DeploymentOut]:
    query = ListDeploymentsQuery(
        application_id=ApplicationID(application_id) if application_id else None,
        before=DeploymentID(before) if before else None,
        limit=limit,
        projects=access.projects,
    )
    return [DeploymentOut.from_dto(item) for item in await handler.handle(query)]


@router.post("/applications/{application_id}/deployments", status_code=202)
async def deploy(
    application_id: UUID, user: CurrentUser, handler: providers.Deploy, body: DeployIn | None = None
) -> DeploymentOut:
    command = DeployCommand(
        application_id=ApplicationID(application_id), created_by=user.email, ref=body.ref if body else None
    )
    return DeploymentOut.from_dto(await handler.handle(command))


@router.get("/deployments/{deployment_id}")
async def get_deployment(deployment_id: UUID, handler: providers.GetDeployment) -> DeploymentOut:
    return DeploymentOut.from_dto(await handler.handle(GetDeploymentQuery(DeploymentID(deployment_id))))


@router.post("/deployments/{deployment_id}/cancel", status_code=202)
async def cancel(deployment_id: UUID, handler: providers.CancelDeployment) -> None:
    await handler.handle(CancelDeploymentCommand(DeploymentID(deployment_id)))


@router.post("/deployments/{deployment_id}/rollback", status_code=202)
async def rollback(deployment_id: UUID, user: CurrentUser, handler: providers.RollBack) -> DeploymentOut:
    command = RollBackCommand(deployment_id=DeploymentID(deployment_id), created_by=user.email)
    return DeploymentOut.from_dto(await handler.handle(command))


@router.get("/deployments/{deployment_id}/logs")
async def get_deployment_log(
    deployment_id: UUID, handler: providers.GetProgress, after: int = 0
) -> DeploymentLog:
    """Up to 1000 lines of the build and start. For more, pass the last `position` as `after`."""
    progress = await handler.handle(GetDeploymentProgressQuery(DeploymentID(deployment_id), after))
    if progress is None:
        raise DeploymentNotFound("Deployment not found")
    return DeploymentLog.from_dto(progress)


@router.get("/applications/{application_id}/jobs")
async def list_jobs(application_id: UUID, handler: providers.ListJobs) -> list[JobOut]:
    """Change them with the application's setting `jobs`."""
    found = await handler.handle(ListJobsQuery(ApplicationID(application_id)))
    return [JobOut.from_dto(item) for item in found]


@router.post("/applications/{application_id}/jobs/{name}/runs", status_code=202)
async def start_job(
    application_id: UUID, name: str, user: CurrentUser, handler: providers.StartJob
) -> JobRunSummary:
    """Run it now. Read job-runs/{id} until in_progress is false."""
    command = StartJobCommand(ApplicationID(application_id), name, user.email)
    return JobRunSummary.from_dto(await handler.handle(command))


@router.get("/applications/{application_id}/jobs/{name}/runs")
async def list_job_runs(
    application_id: UUID, name: str, handler: providers.ListJobRuns
) -> list[JobRunSummary]:
    found = await handler.handle(ListJobRunsQuery(ApplicationID(application_id), name))
    return [JobRunSummary.from_dto(item) for item in found]


@router.get("/job-runs/{run_id}")
async def get_job_run(run_id: UUID, handler: providers.GetJobRun) -> JobRunOut:
    return JobRunOut.from_dto(await handler.handle(GetJobRunQuery(JobRunID(run_id))))


@router.post("/job-runs/{run_id}/cancel", status_code=202)
async def cancel_job_run(run_id: UUID, handler: providers.CancelJobRun) -> None:
    await handler.handle(CancelJobRunCommand(JobRunID(run_id)))


@router.get("/deployments/{deployment_id}/stream")
async def stream(
    deployment_id: UUID,
    deployment: providers.GetDeployment,
    progress: providers.GetProgress,
    last_event_id: Annotated[int, Header()] = 0,
) -> StreamingResponse:
    """Server-sent events: `log` for each line and `status` on changes, until the deployment ends."""
    await deployment.handle(GetDeploymentQuery(DeploymentID(deployment_id)))  # 404 before streaming starts
    return StreamingResponse(
        _events(progress, DeploymentID(deployment_id), last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _events(
    handler: GetDeploymentProgressQueryHandler, deployment_id: DeploymentID, position: int
) -> AsyncIterator[str]:
    status = ""
    idle = 0
    while True:
        progress = await handler.handle(GetDeploymentProgressQuery(deployment_id, position))
        if progress is None:
            return
        for line in progress.lines:
            position = line.position
            data = {"stage": line.stage, "line": line.line, "at": line.created_at.isoformat()}
            yield f"id: {position}\nevent: log\ndata: {json.dumps(data)}\n\n"
        if progress.status != status and not (progress.lines and not progress.in_progress):
            status = progress.status
            yield f"event: status\ndata: {json.dumps({'status': status, 'error': progress.error})}\n\n"
            if not progress.in_progress:
                return
        if not progress.lines:
            idle += 1
            if idle % 15 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1)
