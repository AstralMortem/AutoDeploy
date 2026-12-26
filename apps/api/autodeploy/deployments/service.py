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
from autodeploy.projects.service import resolve_variables


async def create_deployment(
    session: AsyncSession, application: Application, *, trigger: str, created_by: str
) -> Deployment:
    deployment = Deployment(
        application=application,
        trigger=trigger,
        created_by=created_by,
        config=AppConfig.model_validate(application).model_dump(mode="json"),
        variables=encrypt_json(await resolve_variables(session, application.id)),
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
    )
    return await _submit(session, deployment)


async def redeploy_active(session: AsyncSession, application: Application, trigger: str) -> None:
    """Replace the running container with the same version, picking up current resource credentials."""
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
        image=active.image,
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
        max_attempts=3,
    )
    deployment.job_id = job.id
    return deployment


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


async def get_deployment(session: AsyncSession, deployment_id: UUID) -> Deployment:
    return await get_or_404(session, Deployment, deployment_id)
