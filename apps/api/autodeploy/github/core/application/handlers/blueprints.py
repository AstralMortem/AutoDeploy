"""An environment described by a file in a repository. It is only read when somebody asks for it."""

import json
import re
from dataclasses import replace
from typing import Any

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
    ExportedApplication,
    ExportedEnvironmentDTO,
    ExportedLink,
    ExportEnvironmentQuery,
    GetEnvironmentContentQuery,
    ReadBlueprintQuery,
)
from autodeploy.identity.core.domain.access import owner_of
from autodeploy.networking.core.application.services import add_domain
from autodeploy.observability.core.application.queries import AlertRuleDTO, DashboardResultDTO
from autodeploy.observability.core.application.services import put_alert_rule, put_dashboard
from autodeploy.observability.core.domain.alerts import RuleContent
from autodeploy.observability.core.domain.enums import RuleStatus
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.projects.core.application.services import (
    create_application,
    create_project,
    get_environment,
    store_variable,
)
from autodeploy.projects.core.domain.entities import Application, Environment, Project
from autodeploy.projects.core.domain.ids import ProjectID
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.application.services import create_resource, link
from autodeploy.resources.core.domain.entities import Resource
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher

FILE = "autodeploy.yaml"
MAX_DASHBOARD_NAME, MAX_RULE_NAME = 64, 100


def _name(project: Project, name: str, longest: int) -> str:
    """Dashboards and rules of all projects are in one list, so a file must not replace another project's."""
    full = f"{project.name}: {name}"
    if len(full) > longest:
        raise BlueprintNotApplicable(f"{full}: this name may have {longest} characters. Use a shorter one")
    return full


def _fill(project: Project, content: dict[str, Any]) -> dict[str, Any]:
    """$project-api becomes the name of the application api in telemetry. The prefix is safe in a query."""
    prefix = project.service_prefix
    text = re.sub(r"\$project\b(-?)", lambda m: prefix if m[1] else prefix[:-1], json.dumps(content))
    filled: dict[str, Any] = json.loads(text)
    return filled


def _unfill(project: Project, content: dict[str, Any]) -> dict[str, Any]:
    """The other way round, so the file also works for a project with another name."""
    prefix = project.service_prefix
    if not prefix:
        return content
    text = re.sub(rf"(?<![\w-]){re.escape(prefix)}", "$project-", json.dumps(content))
    result: dict[str, Any] = json.loads(text)
    return result


class ReadBlueprintQueryHandler(InstallationQueries, QueryHandler[ReadBlueprintQuery, bytes]):
    async def handle(self, query: ReadBlueprintQuery) -> bytes:
        if query.installation_id is None:
            content = await self._github.read_public_file(query.repository, FILE, query.branch)
        else:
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


class ExportEnvironmentQueryHandler(QueryHandler[ExportEnvironmentQuery, ExportedEnvironmentDTO]):
    def __init__(self, uow: IGitHubUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, query: ExportEnvironmentQuery) -> ExportedEnvironmentDTO:
        async with self._uow:
            environment = await get_environment(self._uow.environments, query.environment_id)
            project, own = environment.project, f"{environment.project.name}: "
            names = [item.name for item in await self._uow.projects.list_all()]
            resources = await self._uow.resources.list_in(environment.id)
            applications = [
                await self._application(application, resources)
                for application in await self._uow.applications.list_in([environment.id])
                if not application.deleting
            ]
            dashboards = [
                replace(
                    DashboardResultDTO.from_entity(item),
                    name=item.name.removeprefix(own),
                    content=DashboardContent.from_dict(_unfill(project, item.content.to_dict())),
                )
                for item in await self._uow.dashboards.list_all()
                if owner_of(item.name, names) == project.name
            ]
            rules = [
                AlertRuleDTO(
                    id=rule.id.value,
                    name=rule.name.removeprefix(own),
                    enabled=rule.enabled,
                    content=RuleContent.from_dict(_unfill(project, rule.content.to_dict())),
                    status=RuleStatus.UNKNOWN,
                    error="",
                    breaches=[],
                )
                for rule in await self._uow.alert_rules.list_all()
                if owner_of(rule.name, names) == project.name
            ]
        return ExportedEnvironmentDTO(
            project=project.name,
            environment=environment.name,
            services={item.name: item.kind for item in resources},
            applications=applications,
            dashboards=dashboards,
            rules=rules,
        )

    async def _application(self, application: Application, resources: list[Resource]) -> ExportedApplication:
        variables = await self._uow.variables.list_for(application.id)
        return ExportedApplication(
            name=application.name,
            config=application.config.to_dict(),
            services=[
                ExportedLink(resource.name, link.variable, link.scheme)
                for resource in resources
                for link in resource.links
                if link.application == application
            ],
            variables={row.name: self._cipher.decrypt(row.value) for row in variables if not row.is_secret},
            secrets=[row.name for row in variables if row.is_secret],
            build_variables=[row.name for row in variables if row.is_build],
            domains=[domain.hostname for domain in await self._uow.domains.list_for(application.id)],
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
        await self._monitor(environment.project, content)

    async def _monitor(self, project: Project, content: BlueprintContent) -> None:
        for item in content.dashboards:
            filled = DashboardContent.from_dict(_fill(project, item.content.to_dict()))
            name = _name(project, item.name, MAX_DASHBOARD_NAME)
            await put_dashboard(self._uow, replace(item, name=name, content=filled))
        for rule in content.rules:
            condition = RuleContent.from_dict(_fill(project, rule.content.to_dict()))
            name = _name(project, rule.name, MAX_RULE_NAME)
            await put_alert_rule(self._uow, replace(rule, name=name, content=condition))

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


class ApplyBlueprintCommandHandler(_BlueprintWork, CommandHandler[ApplyBlueprintCommand, ProjectID]):
    async def handle(self, cmd: ApplyBlueprintCommand) -> ProjectID:
        async with self._uow:
            environment = await get_environment(self._uow.environments, cmd.environment_id)
            if environment.is_preview:
                raise BlueprintNotApplicable("A preview is a copy of its environment. Apply the file there")
            if cmd.only_new:
                await self._refuse_existing(environment, cmd.content)
            await self._apply(environment, cmd.content, cmd.created_by)
            await self._uow.commit()
        return environment.project.id

    async def _refuse_existing(self, environment: Environment, content: BlueprintContent) -> None:
        there = {item.name for item in await self._uow.resources.list_in(environment.id)}
        there |= {item.name for item in await self._uow.applications.list_in([environment.id])}
        if taken := there & {*content.services, *(item.name for item in content.applications)}:
            names = ", ".join(sorted(taken))
            raise BlueprintNotApplicable(f"{names} already exists in {environment.name}. Use another name")
