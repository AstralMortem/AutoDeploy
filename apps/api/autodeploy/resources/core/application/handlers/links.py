from autodeploy.projects.core.application.services import get_application
from autodeploy.resources.core.application.commands import CreateLinkCommand, DeleteLinkCommand
from autodeploy.resources.core.application.exceptions import LinkNotFound
from autodeploy.resources.core.application.handlers.resources import get_resource
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork, Providers
from autodeploy.resources.core.application.queries import LinkResultDTO, ListLinksQuery
from autodeploy.resources.core.application.services import link
from autodeploy.resources.core.domain.entities import Resource, ResourceLink
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


def _describe(providers: Providers, item: ResourceLink, resource: Resource) -> LinkResultDTO:
    names = providers[resource.kind].variables(item.variable, item.scheme, resource.identifier, "")
    return LinkResultDTO.from_entity(item, resource, list(names))


class ListLinksQueryHandler(QueryHandler[ListLinksQuery, list[LinkResultDTO]]):
    def __init__(self, uow: IResourcesUnitOfWork, providers: Providers) -> None:
        self._uow = uow
        self._providers = providers

    async def handle(self, query: ListLinksQuery) -> list[LinkResultDTO]:
        async with self._uow:
            await get_application(self._uow, query.application_id)
            resources = await self._uow.resources.list_used_by(query.application_id)
        return [
            _describe(self._providers, item, resource)
            for resource in resources
            for item in resource.links
            if item.application.id == query.application_id
        ]


class CreateLinkCommandHandler(CommandHandler[CreateLinkCommand, LinkResultDTO]):
    def __init__(self, uow: IResourcesUnitOfWork, providers: Providers) -> None:
        self._uow = uow
        self._providers = providers

    async def handle(self, cmd: CreateLinkCommand) -> LinkResultDTO:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            resource = await get_resource(self._uow, cmd.resource_id)
            created = await link(self._uow, self._providers, application, resource, cmd.variable, cmd.scheme)
            await self._uow.commit()
        return _describe(self._providers, created, resource)


class DeleteLinkCommandHandler(CommandHandler[DeleteLinkCommand, None]):
    def __init__(self, uow: IResourcesUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteLinkCommand) -> None:
        async with self._uow:
            found = await self._uow.resource_links.get(cmd.link_id)
            if found is None:
                raise LinkNotFound("ResourceLink not found")
            await self._uow.resource_links.delete(found)
            await self._uow.commit()
