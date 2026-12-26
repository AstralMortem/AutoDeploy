from autodeploy.projects.core.application.services import get_environment
from autodeploy.resources.core.application.commands import (
    CreateResourceCommand,
    DeleteResourceCommand,
    RotateResourceCommand,
)
from autodeploy.resources.core.application.exceptions import ResourceNotFound
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork, Providers
from autodeploy.resources.core.application.queries import (
    CredentialsDTO,
    ListResourcesQuery,
    ResourceResultDTO,
    RevealResourceQuery,
)
from autodeploy.resources.core.application.services import create_resource, delete_resource, submit
from autodeploy.resources.core.domain.entities import Resource, new_password
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


async def get_resource(uow: IResourcesUnitOfWork, id: ResourceID) -> Resource:
    resource = await uow.resources.get(id)
    if resource is None:
        raise ResourceNotFound("Resource not found")
    return resource


class ListResourcesQueryHandler(QueryHandler[ListResourcesQuery, list[ResourceResultDTO]]):
    def __init__(self, uow: IResourcesUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListResourcesQuery) -> list[ResourceResultDTO]:
        async with self._uow:
            if query.environment_id:
                resources = await self._uow.resources.list_in(query.environment_id)
            else:
                resources = await self._uow.resources.list_all()
        return [ResourceResultDTO.from_entity(resource) for resource in resources]


class CreateResourceCommandHandler(CommandHandler[CreateResourceCommand, ResourceResultDTO]):
    def __init__(self, uow: IResourcesUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: CreateResourceCommand) -> ResourceResultDTO:
        async with self._uow:
            environment = await get_environment(self._uow.environments, cmd.environment_id)
            resource = await create_resource(self._uow, self._cipher, environment, cmd.name, cmd.kind)
            await self._uow.commit()
        return ResourceResultDTO.from_entity(resource)


class RevealResourceQueryHandler(QueryHandler[RevealResourceQuery, CredentialsDTO]):
    """Connection details in plain text."""

    def __init__(self, uow: IResourcesUnitOfWork, providers: Providers, cipher: ICipher) -> None:
        self._uow = uow
        self._providers = providers
        self._cipher = cipher

    async def handle(self, query: RevealResourceQuery) -> CredentialsDTO:
        async with self._uow:
            resource = await get_resource(self._uow, query.resource_id)
        provider = self._providers[resource.kind]
        password = self._cipher.decrypt(resource.password)
        return CredentialsDTO(
            provider.variables(provider.variable, provider.schemes[0], resource.identifier, password)
        )


class RotateResourceCommandHandler(CommandHandler[RotateResourceCommand, None]):
    """New password. The job sets it and restarts every application that uses it."""

    def __init__(self, uow: IResourcesUnitOfWork, cipher: ICipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def handle(self, cmd: RotateResourceCommand) -> None:
        async with self._uow:
            resource = await get_resource(self._uow, cmd.resource_id)
            resource.rotate(self._cipher.encrypt(new_password()))
            await self._uow.resources.update(resource)
            await submit(self._uow, resource, "resource.provision")
            await self._uow.commit()


class DeleteResourceCommandHandler(CommandHandler[DeleteResourceCommand, None]):
    def __init__(self, uow: IResourcesUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteResourceCommand) -> None:
        async with self._uow:
            await delete_resource(self._uow, await get_resource(self._uow, cmd.resource_id))
            await self._uow.commit()
