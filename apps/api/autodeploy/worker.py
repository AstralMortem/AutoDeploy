import asyncio
import signal

from autodeploy.core.config import get_config
from autodeploy.core.db import session_scope
from autodeploy.core.jobs import Worker, periodic
from autodeploy.core.logging import configure_logging
from autodeploy.deployments import engine
from autodeploy.github import jobs as github_jobs
from autodeploy.identity.service import purge_expired
from autodeploy.identity.settings import save
from autodeploy.infrastructure import containers
from autodeploy.infrastructure.status import read_status
from autodeploy.networking import jobs as networking_jobs
from autodeploy.operations import backups
from autodeploy.operations import jobs as operation_jobs
from autodeploy.resources import jobs as resource_jobs

# Importing these modules registers their jobs.
__all__ = [
    "backups",
    "containers",
    "engine",
    "github_jobs",
    "networking_jobs",
    "operation_jobs",
    "resource_jobs",
]


@periodic(15)
async def report_status() -> None:
    async with session_scope() as session:
        await save(session, "server_status", read_status())


@periodic(3600)
async def purge_sessions() -> None:
    async with session_scope() as session:
        await purge_expired(session)


async def main() -> None:
    configure_logging(get_config().log_level)
    worker = Worker({"default": 8, "build": get_config().build_concurrency})
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, worker.stopping.set)
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
