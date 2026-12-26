"""A project described by a file in its repository. The file counts once, when the project is created."""

from autodeploy.deployments.core.application.services import create_deployment
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.github.core.application.commands import BlueprintApplication, CreateFromBlueprintCommand
from autodeploy.github.core.application.exceptions import BlueprintNotFound
from autodeploy.github.core.application.handlers.app import InstallationQueries
from autodeploy.github.core.application.ports import IGitHubUnitOfWork
from autodeploy.github.core.application.queries import ReadBlueprintQuery
from autodeploy.networking.core.application.services import add_domain
from autodeploy.projects.core.application.services import create_application, create_project
from autodeploy.projects.core.domain.entities import Application, Environment, Variable
from autodeploy.projects.core.domain.ids import ProjectID
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.application.services import create_resource, link
from autodeploy.resources.core.domain.entities import Resource
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher

FILE = "autodeploy.yaml"


class ReadBlueprintQueryHandler(InstallationQueries, QueryHandler[ReadBlueprintQuery, bytes]):
    async def handle(self, query: ReadBlueprintQuery) -> bytes:
        repository = await self._repository(query.installation_id, query.repository)
        content = await self._github.read_file(repository, FILE, query.branch)
        if content is None:
            raise BlueprintNotFound(f"{query.repository} has no {FILE} on the branch {query.branch}")
        return content


class CreateFromBlueprintCommandHandler(CommandHandler[CreateFromBlueprintCommand, ProjectID]):
    """All or nothing: a problem in one application leaves no half of a project behind."""

    def __init__(self, uow: IGitHubUnitOfWork, providers: Providers, cipher: ICipher) -> None:
        self._uow = uow
        self._providers = providers
        self._cipher = cipher

    async def handle(self, cmd: CreateFromBlueprintCommand) -> ProjectID:
        async with self._uow:
            project, environment = await create_project(self._uow, cmd.name, cmd.description)
            resources = {
                name: await create_resource(self._uow, self._cipher, environment, name, kind)
                for name, kind in cmd.services.items()
            }
            for item in cmd.applications:
                application = await self._create(environment, resources, item)
                await create_deployment(
                    self._uow, self._cipher, application, trigger=Trigger.MANUAL, created_by=cmd.created_by
                )
            await self._uow.commit()
        return project.id

    async def _create(
        self, environment: Environment, resources: dict[str, Resource], item: BlueprintApplication
    ) -> Application:
        application = await create_application(self._uow, environment, item.name, item.config)
        for use in item.services:
            await link(self._uow, self._providers, application, resources[use.name], use.variable, use.scheme)
        for variable in item.variables:
            await self._uow.variables.add(
                Variable.create(
                    application_id=application.id,
                    name=variable.name,
                    value=None if variable.value is None else self._cipher.encrypt(variable.value),
                    is_secret=variable.is_secret,
                    is_build=variable.is_build,
                )
            )
        for hostname in item.domains:
            await add_domain(self._uow, application, hostname, https=True)
        return application
