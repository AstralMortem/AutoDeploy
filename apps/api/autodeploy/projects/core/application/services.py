"""Steps that several use cases share, also those of other modules. They run in the caller's
transaction and never commit."""

from typing import Any
from uuid import UUID

from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.networking.core.application.services import add_domain, remove_domain
from autodeploy.projects.core.application.commands import VariableInput
from autodeploy.projects.core.application.exceptions import (
    ApplicationNotFound,
    EnvironmentInUse,
    EnvironmentNotFound,
    NameTaken,
)
from autodeploy.projects.core.application.ports import IApplicationsUnitOfWork, IProjectsUnitOfWork
from autodeploy.projects.core.domain.entities import PRODUCTION, Application, Environment, Project, Variable
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.projects.core.domain.repository import IEnvironmentRepository, IVariableRepository
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain import clock


async def get_application(uow: IApplicationsUnitOfWork, id: ApplicationID) -> Application:
    application = await uow.applications.get(id)
    if application is None or application.deleting:
        raise ApplicationNotFound("Application not found")
    return application


async def get_environment(environments: IEnvironmentRepository, id: EnvironmentID) -> Environment:
    environment = await environments.get(id)
    if environment is None:
        raise EnvironmentNotFound("Environment not found")
    return environment


async def create_project(
    uow: IProjectsUnitOfWork, name: str, description: str
) -> tuple[Project, Environment]:
    if await uow.projects.is_name_taken(name):
        raise NameTaken(f"A project named {name} already exists")
    project = Project.create(name=name, description=description)
    await uow.projects.add(project)
    return project, await create_environment(uow, project, PRODUCTION)


async def create_environment(uow: IProjectsUnitOfWork, project: Project, name: str) -> Environment:
    if await uow.environments.is_name_taken(project.id, name):
        raise NameTaken(f"An environment named {name} already exists")
    environment = Environment.create(project=project, name=name)
    await uow.environments.add(environment)
    return environment


async def delete_environment(uow: IProjectsUnitOfWork, environment: Environment) -> None:
    if environment.is_preview and not environment.is_expired:
        environment.expire(clock.now())  # the github module deletes everything in it
        await uow.environments.update(environment)
        return
    if await uow.environments.has_previews(environment.id):
        raise EnvironmentInUse(f"Delete the pull request previews of {environment.name} first")
    if applications := await uow.applications.list_in([environment.id]):
        names = ", ".join(application.name for application in applications)
        raise EnvironmentInUse(f"Delete the applications in {environment.name} first: {names}")
    if await uow.resources.list_in(environment.id):
        raise EnvironmentInUse(f"Delete the databases and queues in {environment.name} first")
    await uow.environments.delete(environment)
    await uow.jobs.enqueue("environment.cleanup", {"network": environment.network}, max_attempts=5)


async def create_application(
    uow: IProjectsUnitOfWork, environment: Environment, name: str, config: AppConfig
) -> Application:
    if await uow.applications.is_name_taken(environment.id, name):
        raise NameTaken(f"An application named {name} already exists in {environment.name}")
    application = Application.create(environment=environment, name=name, config=config)
    await uow.applications.add(application)
    settings = await uow.settings.get(PlatformSettings)
    if application.config.port and settings and settings.apps_domain:
        await add_domain(uow, application, None, https=True)
    return application


async def delete_application(
    uow: IProjectsUnitOfWork, application: Application, delete_volumes: bool
) -> None:
    application.mark_deleting()
    await uow.applications.update(application)
    # Now, not by cascade: their DNS records have to go too.
    for domain in await uow.domains.list_for(application.id):
        await remove_domain(uow, domain)
    payload = {"application_id": str(application.id), "delete_volumes": delete_volumes}
    await uow.jobs.enqueue("application.delete", payload, key=f"app:{application.id}", max_attempts=5)


async def store_variable(
    uow: IProjectsUnitOfWork,
    cipher: ICipher,
    application_id: ApplicationID,
    existing: Variable | None,
    item: VariableInput,
) -> None:
    value = None if item.value is None else cipher.encrypt(item.value)
    if existing is None:
        await uow.variables.add(
            Variable.create(
                application_id=application_id,
                name=item.name,
                value=value,
                is_secret=item.is_secret,
                is_build=item.is_build,
            )
        )
    else:
        existing.change(value=value, is_secret=item.is_secret, is_build=item.is_build)
        await uow.variables.update(existing)


async def snapshot_variables(
    variables: IVariableRepository, cipher: ICipher, application_id: ApplicationID
) -> dict[str, dict[str, Any]]:
    """Decrypted values, for deployments only."""
    return {
        row.name: {"value": cipher.decrypt(row.value), "secret": row.is_secret, "build": row.is_build}
        for row in await variables.list_for(application_id)
    }


async def visible_applications(uow: IApplicationsUnitOfWork, projects: frozenset[UUID]) -> list[Application]:
    return [
        item for item in await uow.applications.list_all() if item.environment.project.id.value in projects
    ]
