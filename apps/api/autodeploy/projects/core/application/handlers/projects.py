from autodeploy.projects.core.application.commands import (
    CreateProjectCommand,
    DeleteProjectCommand,
    UpdateProjectCommand,
)
from autodeploy.projects.core.application.exceptions import NameTaken, ProjectNotFound
from autodeploy.projects.core.application.ports import IProjectsUnitOfWork
from autodeploy.projects.core.application.queries import (
    EnvironmentResultDTO,
    GetProjectQuery,
    ListProjectsQuery,
    ProjectResultDTO,
)
from autodeploy.projects.core.application.services import create_environment, delete_environment
from autodeploy.projects.core.domain.entities import PRODUCTION, Project
from autodeploy.projects.core.domain.ids import ProjectID
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


async def get_project(uow: IProjectsUnitOfWork, id: ProjectID) -> Project:
    project = await uow.projects.get(id)
    if project is None:
        raise ProjectNotFound("Project not found")
    return project


async def _describe(uow: IProjectsUnitOfWork, projects: list[Project]) -> list[ProjectResultDTO]:
    environments = await uow.environments.list_in(project.id for project in projects)
    applications = await uow.applications.list_in(environment.id for environment in environments)
    return [
        ProjectResultDTO.from_entity(
            project,
            [
                EnvironmentResultDTO.from_entity(
                    environment, [item for item in applications if item.environment == environment]
                )
                for environment in environments
                if environment.project == project
            ],
        )
        for project in projects
    ]


class ListProjectsQueryHandler(QueryHandler[ListProjectsQuery, list[ProjectResultDTO]]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListProjectsQuery) -> list[ProjectResultDTO]:
        async with self._uow:
            return await _describe(self._uow, await self._uow.projects.list_all())


class GetProjectQueryHandler(QueryHandler[GetProjectQuery, ProjectResultDTO]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetProjectQuery) -> ProjectResultDTO:
        async with self._uow:
            (result,) = await _describe(self._uow, [await get_project(self._uow, query.project_id)])
            return result


class CreateProjectCommandHandler(CommandHandler[CreateProjectCommand, ProjectResultDTO]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CreateProjectCommand) -> ProjectResultDTO:
        async with self._uow:
            if await self._uow.projects.is_name_taken(cmd.name):
                raise NameTaken(f"A project named {cmd.name} already exists")
            project = Project.create(name=cmd.name, description=cmd.description)
            await self._uow.projects.add(project)
            environment = await create_environment(self._uow, project, PRODUCTION)
            await self._uow.commit()
        return ProjectResultDTO.from_entity(project, [EnvironmentResultDTO.from_entity(environment, [])])


class UpdateProjectCommandHandler(CommandHandler[UpdateProjectCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: UpdateProjectCommand) -> None:
        async with self._uow:
            project = await get_project(self._uow, cmd.project_id)
            project.describe(name=cmd.name, description=cmd.description)
            await self._uow.projects.update(project)
            await self._uow.commit()


class DeleteProjectCommandHandler(CommandHandler[DeleteProjectCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteProjectCommand) -> None:
        async with self._uow:
            project = await get_project(self._uow, cmd.project_id)
            for environment in await self._uow.environments.list_in([project.id]):
                await delete_environment(self._uow, environment)
            await self._uow.projects.delete(project)
            await self._uow.commit()
