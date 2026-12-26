from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.crypto import encrypt_json
from autodeploy.core.db import get_or_404, utcnow
from autodeploy.core.errors import ConflictError
from autodeploy.core.jobs import Job, enqueue
from autodeploy.deployments.models import IN_PROGRESS, Deployment
from autodeploy.projects.models import Application
from autodeploy.projects.schemas import AppConfig
from autodeploy.projects.service import snapshot_variables


@dataclass(frozen=True)
class CommitInfo:
    ref: str
    sha: str | None = None  # resolved while cloning when unknown
    message: str | None = None


async def create_deployment(
    session: AsyncSession,
    application: Application,
    *,
    trigger: str,
    created_by: str,
    commit: CommitInfo | None = None,
) -> Deployment:
    if application.source != "image" and commit is None:
        assert application.branch  # guaranteed by AppConfig
        commit = CommitInfo(ref=application.branch)
    deployment = Deployment(
        application=application,
        trigger=trigger,
        created_by=created_by,
        config=AppConfig.model_validate(application).model_dump(mode="json"),
        variables=encrypt_json(await snapshot_variables(session, application.id)),
        ref=commit.ref if commit else None,
        commit_sha=commit.sha if commit else None,
        commit_message=commit.message if commit else None,
    )
    return await _submit(session, deployment)


async def rollback(session: AsyncSession, target: Deployment, created_by: str) -> Deployment:
    """Run an earlier deployment's image with its settings and variables again."""
    if target.status not in ("superseded", "rolled_back") or not target.image:
        raise ConflictError("Only a deployment that was live before can be rolled back to")
    deployment = Deployment(
        application=target.application,
        trigger="rollback",
        created_by=created_by,
        config=target.config,
        variables=target.variables,
        image=target.image,
        rollback_of=target.id,
        ref=target.ref,
        commit_sha=target.commit_sha,
        commit_message=target.commit_message,
    )
    return await _submit(session, deployment)


async def redeploy_active(
    session: AsyncSession, application: Application, trigger: str, *, rebuild: bool = False
) -> None:
    """Replace the running container with the same version, picking up current resource credentials.

    `rebuild` when the images built here may be gone.
    """
    query = select(Deployment).where(
        Deployment.application_id == application.id, Deployment.status == "active"
    )
    active = await session.scalar(query)
    if active is None or application.stopped or application.deleting:
        return
    deployment = Deployment(
        application=application,
        trigger=trigger,
        created_by="platform",
        config=active.config,
        variables=active.variables,
        image=None if rebuild and active.config.get("source", "image") != "image" else active.image,
        ref=active.ref,
        commit_sha=active.commit_sha,
        commit_message=active.commit_message,
    )
    await _submit(session, deployment)


async def _submit(session: AsyncSession, deployment: Deployment) -> Deployment:
    application = deployment.application
    # Waiting deployments are obsolete now; only the newest one is worth running.
    waiting = await session.scalars(
        select(Deployment).where(
            Deployment.application_id == application.id,
            Deployment.status == "queued",
            Deployment.id != deployment.id,
        )
    )
    for old in waiting.all():
        await cancel(session, old)
    application.stopped = False
    session.add(deployment)
    await session.flush()
    job = await enqueue(
        session,
        "deployment.run",
        {"deployment_id": str(deployment.id)},
        key=f"app:{application.id}",
        lane="build"
        if deployment.config.get("source", "image") != "image" and not deployment.image
        else "default",
        priority=10 if application.environment.name == "production" else 0,
        max_attempts=3,
    )
    deployment.job_id = job.id
    return deployment


async def report(session: AsyncSession, deployment: Deployment) -> None:
    """Tell GitHub about the current state, if the deployment came from there."""
    if deployment.config.get("source") == "github" and deployment.commit_sha:
        payload = {"deployment_id": str(deployment.id)}
        await enqueue(session, "github.report", payload, key=f"report:{deployment.id}", max_attempts=5)


async def cancel(session: AsyncSession, deployment: Deployment) -> None:
    if deployment.status not in IN_PROGRESS:
        raise ConflictError("This deployment has already finished")
    # The lock decides the race with the worker claiming the job.
    job = await session.get(Job, deployment.job_id, with_for_update=True, populate_existing=True)
    if job is not None and job.status == "running":
        job.cancel_requested = True
        return
    if job is not None and job.status == "queued":
        job.status, job.finished_at = "cancelled", utcnow()
    deployment.move_to("cancelled")
    await report(session, deployment)


async def get_deployment(session: AsyncSession, deployment_id: UUID) -> Deployment:
    return await get_or_404(session, Deployment, deployment_id)
