"""Composition of the worker process."""

import asyncio
import signal

import autodeploy.models  # noqa: F401  # foreign keys need every table
from autodeploy.deployments.presentation import jobs as deployment_jobs
from autodeploy.github.presentation import jobs as github_jobs
from autodeploy.identity.presentation import jobs as identity_jobs
from autodeploy.networking.presentation import jobs as networking_jobs
from autodeploy.observability.presentation import jobs as observability_jobs
from autodeploy.operations.presentation import jobs as operation_jobs
from autodeploy.resources.presentation import jobs as resource_jobs
from autodeploy.runtime.presentation import jobs as runtime_jobs
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.jobs import Worker
from autodeploy.shared.infrastructure.logging import configure_logging

# Importing these modules registers their jobs.
__all__ = [
    "deployment_jobs",
    "github_jobs",
    "identity_jobs",
    "networking_jobs",
    "observability_jobs",
    "operation_jobs",
    "resource_jobs",
    "runtime_jobs",
]


async def main() -> None:
    configure_logging(get_config().log_level)
    worker = Worker({"default": 8, "build": get_config().build_concurrency, "job": 4})
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, worker.stopping.set)
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
