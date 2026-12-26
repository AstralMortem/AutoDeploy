"""Used by the scripts: python -m autodeploy.operations.cli backup|after-restore"""

import asyncio
import sys

from sqlalchemy import delete, select, update

import autodeploy.worker  # noqa: F401  # registers the models and jobs
from autodeploy.core.crypto import decrypt
from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.jobs import Job, run_and_wait
from autodeploy.deployments.models import IN_PROGRESS, Deployment
from autodeploy.deployments.service import redeploy_active
from autodeploy.projects.models import Application
from autodeploy.resources.models import Resource
from autodeploy.resources.providers import PROVIDERS


async def after_restore() -> None:
    """Make the server match a restored platform database. Runs while the worker is stopped."""
    async with session_scope() as session:
        # Work that was open when the backup was made.
        await session.execute(delete(Job).where(Job.status.in_(("queued", "running"))))
        await session.execute(
            update(Deployment)
            .where(Deployment.status.in_(IN_PROGRESS))
            .values(status="failed", error="Interrupted by a restore", finished_at=utcnow())
        )
        resources = (await session.scalars(select(Resource).where(Resource.status == "ready"))).all()
    for resource in resources:  # accounts in Redis and RabbitMQ; their data is not part of a backup
        await PROVIDERS[resource.kind].provision(resource.identifier, decrypt(resource.password))
    async with session_scope() as session:
        applications = (await session.scalars(select(Application).where(~Application.deleting))).all()
        for application in applications:
            await redeploy_active(session, application, trigger="restore", rebuild=True)
    print(f"{len(resources)} services restored, {len(applications)} applications checked")


async def main(command: str) -> None:
    if command == "backup":
        result = await run_and_wait("backup.run", {}, seconds=6 * 3600)
        print(result["name"])
    elif command == "after-restore":
        await after_restore()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:])))
