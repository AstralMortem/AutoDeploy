"""One temporary environment per pull request: a copy of the project's template environment.

It gets the template's applications and variables, but its own empty databases and queues. Only for
branches of the same repository: a fork could read the variables.
"""

import re
from dataclasses import replace
from datetime import timedelta

from autodeploy.deployments.core.application.services import create_deployment
from autodeploy.deployments.core.domain.entities import Commit
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.github.core.application.commands import (
    ClosePreviewsCommand,
    SweepPreviewsCommand,
    UpdatePreviewsCommand,
)
from autodeploy.github.core.application.exceptions import PreviewClosing
from autodeploy.github.core.application.ports import IGitHubUnitOfWork
from autodeploy.projects.core.application.services import (
    create_application,
    create_environment,
    delete_application,
    delete_environment,
)
from autodeploy.projects.core.domain.entities import Environment, Variable
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.application.services import create_resource, delete_resource, link
from autodeploy.resources.core.domain.enums import ResourceStatus
from autodeploy.shared.core.application.handlers import CommandHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain import clock

LIFETIME = timedelta(days=7)  # since the last push


class ClosePreviewsCommandHandler(CommandHandler[ClosePreviewsCommand, None]):
    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: ClosePreviewsCommand) -> None:
        async with self._uow:
            environments = await self._uow.environments.list_previews(cmd.repository, cmd.number)
            for environment in environments:
                environment.expire(clock.now())  # the sweep does the rest
                await self._uow.environments.update(environment)
            await self._uow.webhook_events.record_result(
                cmd.delivery_id, f"{len(environments)} previews closed"
            )
            await self._uow.commit()


class UpdatePreviewsCommandHandler(CommandHandler[UpdatePreviewsCommand, None]):
    """Create or refresh the preview of an open pull request."""

    def __init__(self, uow: IGitHubUnitOfWork, providers: Providers, cipher: ICipher) -> None:
        self._uow = uow
        self._providers = providers
        self._cipher = cipher

    async def handle(self, cmd: UpdatePreviewsCommand) -> None:
        async with self._uow:
            environments = await self._uow.environments.list_previews(cmd.repository, cmd.number)
            only_repository = bool(environments)  # the other applications did not change
            if not environments:
                templates = await self._uow.environments.list_templates(cmd.repository, cmd.base)
                environments = [await self._copy(template, cmd) for template in templates]
            for environment in environments:
                await self._refresh(environment, cmd, only_repository=only_repository)
            await self._uow.webhook_events.record_result(cmd.delivery_id, f"{len(environments)} previews")
            await self._uow.commit()

    async def _refresh(
        self, environment: Environment, cmd: UpdatePreviewsCommand, *, only_repository: bool
    ) -> None:
        if environment.is_expired:
            raise PreviewClosing("The previous preview is still being deleted")  # the job is retried
        environment.expire(clock.now() + LIFETIME)
        await self._uow.environments.update(environment)
        commit = Commit(ref=cmd.branch, sha=cmd.commit, message=cmd.title)
        for application in await self._uow.applications.list_in([environment.id]):
            changed = application.config.repository == cmd.repository
            if changed:
                application.configure({"branch": cmd.branch})
                await self._uow.applications.update(application)
            if changed or not only_repository:
                await create_deployment(
                    self._uow,
                    self._cipher,
                    application,
                    trigger=Trigger.PULL_REQUEST,
                    created_by=cmd.author,
                    commit=commit if changed else None,
                )

    async def _copy(self, template: Environment, cmd: UpdatePreviewsCommand) -> Environment:
        repository = re.sub(r"[^a-z0-9]+", "-", cmd.repository.split("/")[1].lower())
        name = f"pr-{cmd.number}-{repository}"[:40].rstrip("-")
        environment = await create_environment(self._uow, template.project, name)
        environment.become_preview(of=template, repository=cmd.repository, number=cmd.number)
        await self._uow.environments.update(environment)

        copies = [
            (
                original,
                await create_resource(self._uow, self._cipher, environment, original.name, original.kind),
            )
            for original in await self._uow.resources.list_in(template.id)
            if original.status is not ResourceStatus.DELETING
        ]
        for source in await self._uow.applications.list_in([template.id]):
            if source.deleting:
                continue
            # Deployed by pull request events instead of pushes.
            config = replace(source.config, auto_deploy=False)
            application = await create_application(self._uow, environment, source.name, config)
            for row in await self._uow.variables.list_for(source.id):
                await self._uow.variables.add(
                    Variable.create(
                        application_id=application.id,
                        name=row.name,
                        value=row.value,
                        is_secret=row.is_secret,
                        is_build=row.is_build,
                    )
                )
            for original, resource in copies:
                for item in original.links:
                    if item.application == source:
                        await link(
                            self._uow, self._providers, application, resource, item.variable, item.scheme
                        )
        return environment


class SweepPreviewsCommandHandler(CommandHandler[SweepPreviewsCommand, None]):
    """Delete expired previews step by step: applications, then resources, then the environment."""

    def __init__(self, uow: IGitHubUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SweepPreviewsCommand) -> None:
        async with self._uow:
            for environment in await self._uow.environments.list_expired_previews(clock.now()):
                await self._sweep(environment)
            await self._uow.commit()

    async def _sweep(self, environment: Environment) -> None:
        applications = await self._uow.applications.list_in([environment.id])
        for application in applications:
            if not application.deleting:
                await delete_application(self._uow, application, delete_volumes=True)
        if applications:
            return
        resources = await self._uow.resources.list_in(environment.id)
        for resource in resources:
            # Also "failed": retried on every round, for example while the database server is down.
            if resource.status is not ResourceStatus.DELETING:
                await delete_resource(self._uow, resource)
        if not resources:
            await delete_environment(self._uow, environment)
