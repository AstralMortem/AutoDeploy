"""Steps that several use cases share, also those of other modules. They run in the caller's
transaction and never commit."""

from autodeploy.deployments.core.application.ports import IDeploymentsUnitOfWork
from autodeploy.deployments.core.domain.entities import Commit, Deployment
from autodeploy.deployments.core.domain.enums import DeploymentStatus, Trigger
from autodeploy.projects.core.application.services import snapshot_variables
from autodeploy.projects.core.domain.entities import Application
from autodeploy.shared.core.application.ports.cipher import ICipher


async def create_deployment(
    uow: IDeploymentsUnitOfWork,
    cipher: ICipher,
    application: Application,
    *,
    trigger: Trigger,
    created_by: str,
    commit: Commit | None = None,
) -> Deployment:
    if commit is None:
        commit = Commit(ref=application.config.branch) if application.config.is_built else Commit()
    deployment = Deployment.create(
        application=application,
        trigger=trigger,
        created_by=created_by,
        variables=cipher.encrypt_json(await snapshot_variables(uow.variables, cipher, application.id)),
        commit=commit,
    )
    await submit(uow, deployment)
    return deployment


async def redeploy_active(
    uow: IDeploymentsUnitOfWork, application: Application, trigger: Trigger, *, rebuild: bool = False
) -> None:
    """Replace the running container with the same version, picking up current resource credentials.

    `rebuild` when the images built here may be gone.
    """
    active = await uow.deployments.get_active(application.id)
    if active is None or application.stopped or application.deleting:
        return
    image = None if rebuild and active.config.is_built else active.image
    await submit(
        uow, active.repeat(application=application, trigger=trigger, created_by="platform", image=image)
    )


async def submit(uow: IDeploymentsUnitOfWork, deployment: Deployment) -> None:
    application = deployment.application
    # Waiting deployments are obsolete now; only the newest one is worth running.
    for waiting in await uow.deployments.list_queued(application.id):
        await cancel(uow, waiting)
    application.set_stopped(False)
    await uow.applications.update(application)
    await uow.deployments.add(deployment)
    job_id = await uow.jobs.enqueue(
        "deployment.run",
        {"deployment_id": str(deployment.id)},
        key=f"app:{application.id}",
        lane="build" if deployment.needs_build else "default",
        priority=10 if application.environment.is_production else 0,
        max_attempts=3,
    )
    deployment.assign_job(job_id)
    await uow.deployments.update(deployment)


async def report(uow: IDeploymentsUnitOfWork, deployment: Deployment) -> None:
    """Tell GitHub about the current state, if the deployment came from there."""
    if deployment.is_on_github:
        payload = {"deployment_id": str(deployment.id)}
        await uow.jobs.enqueue("github.report", payload, key=f"report:{deployment.id}", max_attempts=5)


async def cancel(uow: IDeploymentsUnitOfWork, deployment: Deployment) -> None:
    deployment.ensure_in_progress()
    if await uow.jobs.cancel(deployment.job_id):
        return  # the running job reports the end itself
    deployment.move_to(DeploymentStatus.CANCELLED)
    await uow.deployments.update(deployment)
    await report(uow, deployment)
