from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.projects.core.domain.entities import Application
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.projects.core.domain.repository import IApplicationRepository, IEnvironmentRepository
from autodeploy.resources.core.domain.entities import Resource, ResourceLink
from autodeploy.resources.core.domain.enums import ResourceKind, ResourceStatus
from autodeploy.resources.core.domain.ids import ResourceID, ResourceLinkID
from autodeploy.resources.core.domain.repository import IResourceLinkRepository, IResourceRepository
from autodeploy.resources.infrastructure.orm import ResourceLinkORM, ResourceORM
from autodeploy.shared.infrastructure.db.repository import BaseSARepository


def _link(model: ResourceLinkORM, application: Application) -> ResourceLink:
    return ResourceLink(
        id=ResourceLinkID(model.id),
        resource_id=ResourceID(model.resource_id),
        application=application,
        variable=model.variable,
        scheme=model.scheme,
    )


class SAResourceLinkRepository(
    BaseSARepository[ResourceLink, ResourceLinkORM, ResourceLinkID], IResourceLinkRepository
):
    orm_model = ResourceLinkORM

    def __init__(self, session: AsyncSession, applications: IApplicationRepository) -> None:
        super().__init__(session)
        self._applications = applications

    async def _map(self, models: Sequence[ResourceLinkORM]) -> list[ResourceLink]:
        ids = {ApplicationID(model.application_id) for model in models}
        applications = {item.id.value: item for item in await self._applications.list_by_ids(ids)}
        return [_link(model, applications[model.application_id]) for model in models]

    def update_model(self, model: ResourceLinkORM, entity: ResourceLink) -> None:
        model.application_id = entity.application.id.value
        model.resource_id = entity.resource_id.value
        model.variable = entity.variable
        model.scheme = entity.scheme

    async def list_of(self, resources: Sequence[ResourceORM]) -> list[ResourceLink]:
        keys = [model.id for model in resources]
        query = select(ResourceLinkORM).where(ResourceLinkORM.resource_id.in_(keys))
        return await self._all(query.order_by(ResourceLinkORM.id))

    async def is_variable_taken(self, application_id: ApplicationID, variable: str) -> bool:
        return await self._exists(
            select(ResourceLinkORM.id).where(
                ResourceLinkORM.application_id == application_id.value,
                ResourceLinkORM.variable == variable,
            )
        )


class SAResourceRepository(BaseSARepository[Resource, ResourceORM, ResourceID], IResourceRepository):
    orm_model = ResourceORM

    def __init__(
        self,
        session: AsyncSession,
        environments: IEnvironmentRepository,
        links: SAResourceLinkRepository,
    ) -> None:
        super().__init__(session)
        self._environments = environments
        self._links = links

    async def _map(self, models: Sequence[ResourceORM]) -> list[Resource]:
        ids = {EnvironmentID(model.environment_id) for model in models}
        environments = {item.id.value: item for item in await self._environments.list_by_ids(ids)}
        links = await self._links.list_of(models)
        return [
            Resource(
                id=ResourceID(model.id),
                environment=environments[model.environment_id],
                name=model.name,
                kind=ResourceKind(model.kind),
                password=model.password,
                created_at=model.created_at,
                status=ResourceStatus(model.status),
                error=model.error,
                usage=model.usage,
                links=[link for link in links if link.resource_id.value == model.id],
            )
            for model in models
        ]

    def update_model(self, model: ResourceORM, entity: Resource) -> None:
        model.environment_id = entity.environment.id.value
        model.name = entity.name
        model.kind = entity.kind.value
        model.password = entity.password
        model.created_at = entity.created_at
        model.status = entity.status.value
        model.error = entity.error
        model.usage = entity.usage

    async def list_all(self) -> list[Resource]:
        return await self._all(select(ResourceORM).order_by(ResourceORM.created_at))

    async def list_in(self, environment_id: EnvironmentID) -> list[Resource]:
        query = select(ResourceORM).where(ResourceORM.environment_id == environment_id.value)
        return await self._all(query.order_by(ResourceORM.created_at))

    async def list_used_by(self, application_id: ApplicationID) -> list[Resource]:
        used = select(ResourceLinkORM.resource_id).where(
            ResourceLinkORM.application_id == application_id.value
        )
        return await self._all(
            select(ResourceORM).where(ResourceORM.id.in_(used)).order_by(ResourceORM.created_at)
        )

    async def list_ready(self, kind: ResourceKind | None = None) -> list[Resource]:
        query = select(ResourceORM).where(ResourceORM.status == ResourceStatus.READY.value)
        if kind:
            query = query.where(ResourceORM.kind == kind.value)
        return await self._all(query)

    async def get_by_identifier(self, kind: ResourceKind, identifier: str) -> Resource | None:
        # The identifier is the end of the id, which the database cannot look up directly.
        resources = await self._all(select(ResourceORM).where(ResourceORM.kind == kind.value))
        return next((item for item in resources if item.identifier == identifier), None)

    async def is_name_taken(self, environment_id: EnvironmentID, name: str) -> bool:
        return await self._exists(
            select(ResourceORM.id).where(
                ResourceORM.environment_id == environment_id.value, ResourceORM.name == name
            )
        )
