from autodeploy.projects.core.application.commands import (
    ControlApplicationCommand,
    CreateApplicationCommand,
    DeleteApplicationCommand,
    UpdateApplicationCommand,
)
from autodeploy.projects.core.application.exceptions import LogsUnavailable
from autodeploy.projects.core.application.ports import IApplicationsUnitOfWork, IProjectsUnitOfWork
from autodeploy.projects.core.application.queries import (
    ApplicationResultDTO,
    GetApplicationQuery,
    GetContainerLogsQuery,
)
from autodeploy.projects.core.application.services import (
    create_application,
    delete_application,
    get_application,
    get_environment,
)
from autodeploy.projects.core.domain.enums import ControlAction
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.jobs import IWorkerCalls

MAX_LOG_LINES = 2000


class CreateApplicationCommandHandler(CommandHandler[CreateApplicationCommand, ApplicationResultDTO]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CreateApplicationCommand) -> ApplicationResultDTO:
        async with self._uow:
            environment = await get_environment(self._uow.environments, cmd.environment_id)
            application = await create_application(self._uow, environment, cmd.name, cmd.config)
            await self._uow.commit()
        return ApplicationResultDTO.from_entity(application)


class GetApplicationQueryHandler(QueryHandler[GetApplicationQuery, ApplicationResultDTO]):
    def __init__(self, uow: IApplicationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetApplicationQuery) -> ApplicationResultDTO:
        async with self._uow:
            return ApplicationResultDTO.from_entity(await get_application(self._uow, query.application_id))


class UpdateApplicationCommandHandler(CommandHandler[UpdateApplicationCommand, ApplicationResultDTO]):
    def __init__(self, uow: IApplicationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: UpdateApplicationCommand) -> ApplicationResultDTO:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            application.configure(cmd.changes)
            await self._uow.applications.update(application)
            await self._uow.commit()
        return ApplicationResultDTO.from_entity(application)


class DeleteApplicationCommandHandler(CommandHandler[DeleteApplicationCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteApplicationCommand) -> None:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            await delete_application(self._uow, application, cmd.delete_volumes)
            await self._uow.commit()


class ControlApplicationCommandHandler(CommandHandler[ControlApplicationCommand, None]):
    def __init__(self, uow: IApplicationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: ControlApplicationCommand) -> None:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            application.set_stopped(cmd.action is ControlAction.STOP)
            await self._uow.applications.update(application)
            payload = {"application_id": str(application.id), "action": cmd.action.value}
            await self._uow.jobs.enqueue("application.control", payload, key=f"app:{application.id}")
            await self._uow.commit()


class GetContainerLogsQueryHandler(QueryHandler[GetContainerLogsQuery, list[str]]):
    def __init__(self, uow: IApplicationsUnitOfWork, worker: IWorkerCalls) -> None:
        self._uow = uow
        self._worker = worker

    async def handle(self, query: GetContainerLogsQuery) -> list[str]:
        async with self._uow:
            await get_application(self._uow, query.application_id)
        payload = {
            "application_id": str(query.application_id),
            "tail": min(max(query.tail, 1), MAX_LOG_LINES),
        }
        try:
            result = await self._worker.run_and_wait("application.logs", payload)
        except TimeoutError, RuntimeError:
            raise LogsUnavailable("The worker did not return logs. Is it running?") from None
        lines: list[str] = result["lines"]
        return lines
