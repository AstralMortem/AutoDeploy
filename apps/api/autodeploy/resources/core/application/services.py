"""Steps that several use cases share, also those of other modules. They run in the caller's
transaction and never commit."""

from autodeploy.deployments.core.application.ports import IDeploymentsUnitOfWork
from autodeploy.projects.core.domain.entities import Application, Environment
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.resources.core.application.exceptions import (
    ResourceNameTaken,
    ResourceNotReady,
    ServiceNotInstalled,
    UnknownScheme,
    VariableTaken,
)
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork, Providers
from autodeploy.resources.core.domain.entities import Resource, ResourceLink, new_password
from autodeploy.resources.core.domain.enums import ResourceKind, ResourceStatus
from autodeploy.resources.core.domain.settings import ServicesStatus
from autodeploy.shared.core.application.ports.cipher import ICipher


async def submit(uow: IDeploymentsUnitOfWork, resource: Resource, job: str) -> None:
    payload = {"resource_id": str(resource.id)}
    # Before deployments: those occupy a worker slot while they wait for it.
    await uow.jobs.enqueue(job, payload, key=f"resource:{resource.id}", priority=20, max_attempts=4)


async def create_resource(
    uow: IResourcesUnitOfWork, cipher: ICipher, environment: Environment, name: str, kind: ResourceKind
) -> Resource:
    status = await uow.settings.get(ServicesStatus)
    if status is None or not status.services[kind].installed:
        raise ServiceNotInstalled(
            f"{kind} is not installed. Enable the services profile, see docs/operations.md"
        )
    if await uow.resources.is_name_taken(environment.id, name):
        raise ResourceNameTaken(f"A resource named {name} already exists in {environment.name}")
    resource = Resource.create(
        environment=environment, name=name, kind=kind, password=cipher.encrypt(new_password())
    )
    await uow.resources.add(resource)
    await submit(uow, resource, "resource.provision")
    return resource


async def delete_resource(uow: IResourcesUnitOfWork, resource: Resource) -> None:
    resource.mark_deleting()
    await uow.resources.update(resource)
    await submit(uow, resource, "resource.remove")


async def link(
    uow: IResourcesUnitOfWork,
    providers: Providers,
    application: Application,
    resource: Resource,
    variable: str | None,
    scheme: str | None,
) -> ResourceLink:
    provider = providers[resource.kind]
    resource.ensure_linkable(application)
    if scheme and scheme not in provider.schemes:
        raise UnknownScheme(f"Scheme must be one of {', '.join(provider.schemes)}")
    variable = variable or provider.variable
    if await uow.resource_links.is_variable_taken(application.id, variable):
        raise VariableTaken(f"{variable} is already provided by another resource")
    created = resource.link_to(application, variable=variable, scheme=scheme or provider.schemes[0])
    await uow.resource_links.add(created)
    return created


async def linked_variables(
    uow: IDeploymentsUnitOfWork, providers: Providers, cipher: ICipher, application_id: ApplicationID
) -> dict[str, str]:
    """What the application's resources inject. Refuses while one of them is not ready."""
    result: dict[str, str] = {}
    for resource in await uow.resources.list_used_by(application_id):
        if resource.status is not ResourceStatus.READY:
            raise ResourceNotReady(f"{resource.kind} resource {resource.name} is {resource.status}")
        password = cipher.decrypt(resource.password)
        for item in resource.links:
            if item.application.id == application_id:
                result |= providers[resource.kind].variables(
                    item.variable, item.scheme, resource.identifier, password
                )
    return result
