"""An environment described by a file in a repository. It is only read when somebody asks for it."""

from autodeploy.deployments.core.application.services import create_deployment
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.github.core.application.commands import (
    ApplyBlueprintCommand,
    BlueprintContent,
    CreateFromBlueprintCommand,
    ServiceUse,
)
from autodeploy.github.core.application.exceptions import BlueprintNotApplicable, BlueprintNotFound
from autodeploy.github.core.application.handlers.app import InstallationQueries
from autodeploy.github.core.application.ports import IGitHubUnitOfWork
from autodeploy.github.core.application.queries import (
    EnvironmentContentDTO,
    GetEnvironmentContentQuery,
    ReadBlueprintQuery,
)
from autodeploy.networking.core.application.services import add_domain
from autodeploy.projects.core.application.services import (
    create_application,
    create_project,
    get_environment,
    store_variable,
)
from autodeploy.projects.core.domain.entities import Application, Environment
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


class GetEnvironmentContentQueryHandler(QueryHandler[GetEnvironmentContentQuery, EnvironmentContentDTO]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetEnvironmentContentQuery) -> EnvironmentContentDTO:
        async with self._uow:
            environment = await get_environment(self._uow.environments, query.environment_id)
            return EnvironmentContentDTO(
                services=[item.name for item in await self._uow.resources.list_in(environment.id)],
                applications={
                    item.name: {row.name for row in await self._uow.variables.list_for(item.id)}
                    for item in await self._uow.applications.list_in([environment.id])
                },
            )


class _BlueprintWork:
    def __init__(self, uow: IGitHubUnitOfWork, providers: Providers, cipher: ICipher) -> None:
        self._uow = uow
        self._providers = providers
        self._cipher = cipher

    async def _apply(self, environment: Environment, content: BlueprintContent, created_by: str) -> None:
        """Make the environment match the file, and deploy. What the file does not mention stays: it may
        have been added by hand, and a database cannot be brought back."""
        resources = {item.name: item for item in await self._uow.resources.list_in(environment.id)}
        for name, kind in content.services.items():
            if name not in resources:
                resources[name] = await create_resource(self._uow, self._cipher, environment, name, kind)
            elif resources[name].kind is not kind:
                raise BlueprintNotApplicable(
                    f"{name} is a {resources[name].kind} here and {kind} in the file. Use another name"
                )
        existing = {item.name: item for item in await self._uow.applications.list_in([environment.id])}
        for item in content.applications:
            application = existing.get(item.name)
            if application is None:
                application = await create_application(self._uow, environment, item.name, item.config)
            elif application.deleting:
                raise BlueprintNotApplicable(f"{item.name} is still being deleted. Try again in a moment")
            else:
                application.configure(item.config.to_dict())
                await self._uow.applications.update(application)
            await self._link(application, resources, item.services)
            variables = {row.name: row for row in await self._uow.variables.list_for(application.id)}
            for variable in item.variables:
                await store_variable(
                    self._uow, self._cipher, application.id, variables.get(variable.name), variable
                )
            domains = {domain.hostname for domain in await self._uow.domains.list_for(application.id)}
            for hostname in item.domains:
                if hostname not in domains:
                    await add_domain(self._uow, application, hostname, https=True)
            await create_deployment(
                self._uow, self._cipher, application, trigger=Trigger.MANUAL, created_by=created_by
            )

    async def _link(
        self, application: Application, resources: dict[str, Resource], uses: list[ServiceUse]
    ) -> None:
        wanted: dict[str, tuple[Resource, str]] = {}  # by variable
        for use in uses:
            resource = resources[use.name]
            provider = self._providers[resource.kind]
            variable = use.variable or provider.variable
            if variable in wanted:
                raise BlueprintNotApplicable(f"{application.name}: two services provide {variable}")
            wanted[variable] = (resource, use.scheme or provider.schemes[0])
        used = {use.name for use in uses}
        for resource in resources.values():
            for item in [item for item in resource.links if item.application == application]:
                if wanted.get(item.variable) == (resource, item.scheme):
                    del wanted[item.variable]
                elif item.variable in wanted or resource.name in used:
                    await self._uow.resource_links.delete(item)
        for variable, (resource, scheme) in wanted.items():
            await link(self._uow, self._providers, application, resource, variable, scheme)


class CreateFromBlueprintCommandHandler(
    _BlueprintWork, CommandHandler[CreateFromBlueprintCommand, ProjectID]
):
    """All or nothing: a problem in one application leaves no half of a project behind."""

    async def handle(self, cmd: CreateFromBlueprintCommand) -> ProjectID:
        async with self._uow:
            project, environment = await create_project(self._uow, cmd.name, cmd.description)
            await self._apply(environment, cmd.content, cmd.created_by)
            await self._uow.commit()
        return project.id


class ApplyBlueprintCommandHandler(_BlueprintWork, CommandHandler[ApplyBlueprintCommand, None]):
    async def handle(self, cmd: ApplyBlueprintCommand) -> None:
        async with self._uow:
            environment = await get_environment(self._uow.environments, cmd.environment_id)
            if environment.is_preview:
                raise BlueprintNotApplicable("A preview is a copy of its environment. Apply the file there")
            await self._apply(environment, cmd.content, cmd.created_by)
            await self._uow.commit()
