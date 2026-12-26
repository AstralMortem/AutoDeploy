"""Used by the scripts: python -m autodeploy.operations.cli backup|after-restore"""

import asyncio
import sys

# This is an entry point like autodeploy/worker.py. It stays here because scripts/ of any version call it.
import autodeploy.worker  # noqa: F401  # registers the models and jobs
from autodeploy.operations.core.application.commands import RecoverServerCommand
from autodeploy.operations.core.application.handlers.recovery import RecoverServerCommandHandler
from autodeploy.resources.presentation.providers import get_providers
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.jobs import WorkerCalls
from autodeploy.unit_of_work import SAUnitOfWork


async def after_restore() -> None:
    handler = RecoverServerCommandHandler(SAUnitOfWork(), get_providers(), get_cipher())
    result = await handler.handle(RecoverServerCommand())
    print(f"{result.services} services restored, {result.applications} applications checked")


async def main(command: str) -> None:
    if command == "backup":
        result = await WorkerCalls().run_and_wait("backup.run", {}, seconds=6 * 3600)
        print(result["name"])
    elif command == "after-restore":
        await after_restore()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:])))
