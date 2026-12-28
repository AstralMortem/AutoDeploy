from autodeploy.deployments.core.application.services import redeploy_active
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.operations.core.application.commands import RecoverServerCommand, RecoveryResultDTO
from autodeploy.operations.core.application.ports import IOperationsUnitOfWork
from autodeploy.resources.core.application.ports import Providers
from autodeploy.shared.core.application.handlers import CommandHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


class RecoverServerCommandHandler(CommandHandler[RecoverServerCommand, RecoveryResultDTO]):
    """Make the server match a restored platform database. Runs while the worker is stopped."""

    def __init__(self, uow: IOperationsUnitOfWork, providers: Providers, cipher: ICipher) -> None:
        self._uow = uow
        self._providers = providers
        self._cipher = cipher

    async def handle(self, cmd: RecoverServerCommand) -> RecoveryResultDTO:
        async with self._uow:
            # Work that was open when the backup was made.
            await self._uow.jobs.drop_open()
            await self._uow.deployments.fail_unfinished("Interrupted by a restore")
            await self._uow.job_runs.fail_unfinished("Interrupted by a restore")
            resources = await self._uow.resources.list_ready()
            await self._uow.commit()
        for resource in resources:  # accounts in Redis and RabbitMQ; their data is not part of a backup
            password = self._cipher.decrypt(resource.password)
            await self._providers[resource.kind].provision(resource.identifier, password)
        async with self._uow:
            applications = [
                application
                for application in await self._uow.applications.list_all()
                if not application.deleting
            ]
            for application in applications:
                await redeploy_active(self._uow, application, Trigger.RESTORE, rebuild=True)
            await self._uow.commit()
        return RecoveryResultDTO(services=len(resources), applications=len(applications))
