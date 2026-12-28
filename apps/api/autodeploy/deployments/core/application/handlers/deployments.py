from autodeploy.deployments.core.application.commands import (
    CancelDeploymentCommand,
    DeployCommand,
    RollBackCommand,
)
from autodeploy.deployments.core.application.exceptions import DeploymentNotFound, NoCommits
from autodeploy.deployments.core.application.ports import IDeploymentsUnitOfWork
from autodeploy.deployments.core.application.queries import (
    DeploymentProgressDTO,
    DeploymentResultDTO,
    GetDeploymentProgressQuery,
    GetDeploymentQuery,
    ListDeploymentsQuery,
    LogLineDTO,
)
from autodeploy.deployments.core.application.services import cancel, create_deployment, submit
from autodeploy.deployments.core.domain.entities import Commit, Deployment
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.projects.core.application.services import get_application, visible_applications
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher

MAX_PAGE = 100
MAX_LINES = 1000


async def get_deployment(uow: IDeploymentsUnitOfWork, id: DeploymentID) -> Deployment:
    deployment = await uow.deployments.get(id)
    if deployment is None:
        raise DeploymentNotFound("Deployment not found")
    return deployment


class ListDeploymentsQueryHandler(QueryHandler[ListDeploymentsQuery, list[DeploymentResultDTO]]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListDeploymentsQuery) -> list[DeploymentResultDTO]:
        limit = min(max(query.limit, 1), MAX_PAGE)
        async with self._uow:
            among = None
            if query.projects is not None:
                among = [item.id for item in await visible_applications(self._uow, query.projects)]
            found = await self._uow.deployments.list_newest(limit, query.application_id, query.before, among)
        return [DeploymentResultDTO.from_entity(deployment) for deployment in found]


class GetDeploymentQueryHandler(QueryHandler[GetDeploymentQuery, DeploymentResultDTO]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetDeploymentQuery) -> DeploymentResultDTO:
        async with self._uow:
            return DeploymentResultDTO.from_entity(await get_deployment(self._uow, query.deployment_id))


class GetDeploymentProgressQueryHandler(
    QueryHandler[GetDeploymentProgressQuery, DeploymentProgressDTO | None]
):
    """None when the deployment is gone, which may happen while somebody watches it."""

    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetDeploymentProgressQuery) -> DeploymentProgressDTO | None:
        async with self._uow:
            # Status first: when it is final, the lines read after it are complete.
            deployment = await self._uow.deployments.get(query.deployment_id)
            if deployment is None:
                return None
            lines = await self._uow.deployment_logs.list_after(query.deployment_id, query.after, MAX_LINES)
        return DeploymentProgressDTO(
            status=deployment.status.value,
            in_progress=deployment.status.in_progress,
            error=deployment.error,
            lines=[LogLineDTO.from_entity(line) for line in lines],
        )


class DeployCommandHandler(CommandHandler[DeployCommand, DeploymentResultDTO]):
    def __init__(self, uow: IDeploymentsUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: DeployCommand) -> DeploymentResultDTO:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            if cmd.ref and not application.config.is_built:
                raise NoCommits("This application deploys an image, which has no commits")
            deployment = await create_deployment(
                self._uow,
                self._cipher,
                application,
                trigger=Trigger.MANUAL,
                created_by=cmd.created_by,
                commit=Commit(ref=cmd.ref) if cmd.ref else None,
            )
            await self._uow.commit()
        return DeploymentResultDTO.from_entity(deployment)


class CancelDeploymentCommandHandler(CommandHandler[CancelDeploymentCommand, None]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CancelDeploymentCommand) -> None:
        async with self._uow:
            await cancel(self._uow, await get_deployment(self._uow, cmd.deployment_id))
            await self._uow.commit()


class RollBackCommandHandler(CommandHandler[RollBackCommand, DeploymentResultDTO]):
    def __init__(self, uow: IDeploymentsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RollBackCommand) -> DeploymentResultDTO:
        async with self._uow:
            target = await get_deployment(self._uow, cmd.deployment_id)
            deployment = target.roll_back(cmd.created_by)
            await submit(self._uow, deployment)
            await self._uow.commit()
        return DeploymentResultDTO.from_entity(deployment)
