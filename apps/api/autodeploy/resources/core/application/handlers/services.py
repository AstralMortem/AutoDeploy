"""The shared services themselves. Provisioning takes a while, so it runs between transactions."""

import asyncio

from autodeploy.deployments.core.application.services import redeploy_active
from autodeploy.deployments.core.domain.enums import Trigger
from autodeploy.resources.core.application.commands import (
    CheckServicesCommand,
    MeasureUsageCommand,
    ProvisionResourceCommand,
    RemoveResourceCommand,
)
from autodeploy.resources.core.application.ports import IResourcesUnitOfWork, IServiceProvider, Providers
from autodeploy.resources.core.application.queries import GetServicesQuery
from autodeploy.resources.core.domain.entities import Resource
from autodeploy.resources.core.domain.ids import ResourceID
from autodeploy.resources.core.domain.settings import ServicesStatus, ServiceStatus
from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher


class GetServicesQueryHandler(QueryHandler[GetServicesQuery, ServicesStatus | None]):
    def __init__(self, uow: IResourcesUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetServicesQuery) -> ServicesStatus | None:
        async with self._uow:
            return await self._uow.settings.get(ServicesStatus)


class _ServiceWork:
    def __init__(self, uow: IResourcesUnitOfWork, providers: Providers) -> None:
        self._uow = uow
        self._providers = providers

    async def _load(self, id: ResourceID) -> Resource | None:
        async with self._uow:
            return await self._uow.resources.get(id)

    async def _fail(self, id: ResourceID, error: Exception) -> None:
        async with self._uow:
            if resource := await self._uow.resources.get(id):
                resource.mark_failed(error)
                await self._uow.resources.update(resource)
                await self._uow.commit()


class ProvisionResourceCommandHandler(_ServiceWork, CommandHandler[ProvisionResourceCommand, None]):
    def __init__(self, uow: IResourcesUnitOfWork, providers: Providers, cipher: ICipher) -> None:
        super().__init__(uow, providers)
        self._cipher = cipher

    async def handle(self, cmd: ProvisionResourceCommand) -> None:
        resource = await self._load(cmd.resource_id)
        if resource is None:
            return
        try:
            password = self._cipher.decrypt(resource.password)
            await self._providers[resource.kind].provision(resource.identifier, password)
        except Exception as error:
            await self._fail(resource.id, error)
            raise
        async with self._uow:
            current = await self._uow.resources.get(resource.id)
            if current is None:
                return
            current.mark_ready()
            await self._uow.resources.update(current)
            # After a rotation, running containers still hold the old password.
            for application in current.users:
                await redeploy_active(self._uow, application, Trigger.CREDENTIALS)
            await self._uow.commit()


class RemoveResourceCommandHandler(_ServiceWork, CommandHandler[RemoveResourceCommand, None]):
    async def handle(self, cmd: RemoveResourceCommand) -> None:
        resource = await self._load(cmd.resource_id)
        if resource is None:
            return
        try:
            await self._providers[resource.kind].remove(resource.identifier)
        except Exception as error:
            await self._fail(resource.id, error)
            raise
        async with self._uow:
            await self._uow.resources.delete(resource)
            await self._uow.commit()


class CheckServicesCommandHandler(CommandHandler[CheckServicesCommand, None]):
    def __init__(self, uow: IResourcesUnitOfWork, providers: Providers, engine: IContainerEngine) -> None:
        self._uow = uow
        self._providers = providers
        self._engine = engine

    async def handle(self, cmd: CheckServicesCommand) -> None:
        results = await asyncio.gather(*(self._check(item) for item in self._providers.values()))
        services = {str(kind): result for kind, result in zip(self._providers, results, strict=True)}
        async with self._uow:
            await self._uow.settings.put(ServicesStatus(services=services))
            await self._uow.commit()

    async def _check(self, provider: IServiceProvider) -> ServiceStatus:
        if not await self._engine.exists(provider.container):
            return ServiceStatus()
        try:
            await provider.ping()
        except Exception as error:
            return ServiceStatus(installed=True, error=f"{type(error).__name__}: {error}"[:300])
        return ServiceStatus(installed=True, healthy=True)


class MeasureUsageCommandHandler(_ServiceWork, CommandHandler[MeasureUsageCommand, None]):
    async def handle(self, cmd: MeasureUsageCommand) -> None:
        async with self._uow:
            status = await self._uow.settings.get(ServicesStatus)
            resources = await self._uow.resources.list_ready()
        for resource in resources:
            if status is None or not status.services[resource.kind].healthy:
                continue
            usage = await self._providers[resource.kind].usage(resource.identifier)
            async with self._uow:
                if current := await self._uow.resources.get(resource.id):
                    current.measure(usage)
                    await self._uow.resources.update(current)
                    await self._uow.commit()
