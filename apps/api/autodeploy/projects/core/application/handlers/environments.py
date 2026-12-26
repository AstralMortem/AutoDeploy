from autodeploy.projects.core.application.commands import (
    CreateEnvironmentCommand,
    DeleteEnvironmentCommand,
    SetPreviewsCommand,
)
from autodeploy.projects.core.application.exceptions import PreviewsNotPossible
from autodeploy.projects.core.application.handlers.projects import get_project
from autodeploy.projects.core.application.ports import IProjectsUnitOfWork
from autodeploy.projects.core.application.queries import EnvironmentResultDTO
from autodeploy.projects.core.application.services import (
    create_environment,
    delete_environment,
    get_environment,
)
from autodeploy.projects.core.domain.entities import Environment
from autodeploy.shared.core.application.handlers import CommandHandler


class CreateEnvironmentCommandHandler(CommandHandler[CreateEnvironmentCommand, EnvironmentResultDTO]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CreateEnvironmentCommand) -> EnvironmentResultDTO:
        async with self._uow:
            project = await get_project(self._uow, cmd.project_id)
            environment = await create_environment(self._uow, project, cmd.name)
            await self._uow.commit()
        return EnvironmentResultDTO.from_entity(environment, [])


class SetPreviewsCommandHandler(CommandHandler[SetPreviewsCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SetPreviewsCommand) -> None:
        async with self._uow:
            environment = await get_environment(self._uow.environments, cmd.environment_id)
            if environment.is_preview:
                raise PreviewsNotPossible("This environment is a preview itself")
            if cmd.enabled:
                await self._check_only_template(environment)
            environment.set_previews(cmd.enabled)
            await self._uow.environments.update(environment)
            await self._uow.commit()

    async def _check_only_template(self, environment: Environment) -> None:
        if other := await self._uow.environments.get_other_template(environment):
            raise PreviewsNotPossible(f"Previews are already created from {other.name}")


class DeleteEnvironmentCommandHandler(CommandHandler[DeleteEnvironmentCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteEnvironmentCommand) -> None:
        async with self._uow:
            await delete_environment(
                self._uow, await get_environment(self._uow.environments, cmd.environment_id)
            )
            await self._uow.commit()
