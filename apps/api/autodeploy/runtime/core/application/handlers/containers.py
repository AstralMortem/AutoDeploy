from collections.abc import Sequence

from autodeploy.projects.core.domain.enums import ControlAction, RuntimeStatus
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.runtime.core.application.commands import (
    ControlContainersCommand,
    ReconcileNetworksCommand,
    RemoveApplicationCommand,
    RemoveNetworkCommand,
    ReportRuntimeCommand,
)
from autodeploy.runtime.core.application.exceptions import ContainerEngineFailed
from autodeploy.runtime.core.application.ports import IContainerEngine, IRuntimeUnitOfWork
from autodeploy.runtime.core.application.queries import ReadContainerLogsQuery
from autodeploy.runtime.core.application.services import attach_platform
from autodeploy.runtime.core.domain.value_objects import PlatformContainer
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


class ControlContainersCommandHandler(CommandHandler[ControlContainersCommand, None]):
    def __init__(self, engine: IContainerEngine) -> None:
        self._engine = engine

    async def handle(self, cmd: ControlContainersCommand) -> None:
        actions = {
            ControlAction.START: self._engine.start,
            ControlAction.STOP: self._engine.stop,
            ControlAction.RESTART: self._engine.restart,
        }
        for container in await self._engine.application_containers(cmd.application_id):
            await actions[cmd.action](container.id)


class ReadContainerLogsQueryHandler(QueryHandler[ReadContainerLogsQuery, list[str]]):
    def __init__(self, engine: IContainerEngine) -> None:
        self._engine = engine

    async def handle(self, query: ReadContainerLogsQuery) -> list[str]:
        lines: list[str] = []
        for container in await self._engine.application_containers(query.application_id):
            lines += await self._engine.logs(container.id, query.tail)
        return sorted(lines)[-query.tail :]  # lines start with an ISO timestamp


class RemoveApplicationCommandHandler(CommandHandler[RemoveApplicationCommand, None]):
    """The end of an application: containers and images first, then its rows."""

    def __init__(self, uow: IRuntimeUnitOfWork, engine: IContainerEngine) -> None:
        self._uow = uow
        self._engine = engine

    async def handle(self, cmd: RemoveApplicationCommand) -> None:
        for container in await self._engine.application_containers(cmd.application_id):
            await self._engine.stop(container.id)
            await self._engine.remove(container.id)
        for job in await self._engine.job_containers(cmd.application_id):
            await self._engine.remove(job)
        for tag in await self._engine.application_images(cmd.application_id):
            await self._engine.remove_image(tag)
        async with self._uow:
            application = await self._uow.applications.get(cmd.application_id)
            if application is None:
                return
            if cmd.delete_volumes:
                for volume in application.volume_names.values():
                    await self._engine.remove_volume(volume)
            await self._uow.applications.delete(application)
            await self._uow.commit()


class RemoveNetworkCommandHandler(CommandHandler[RemoveNetworkCommand, None]):
    def __init__(self, engine: IContainerEngine) -> None:
        self._engine = engine

    async def handle(self, cmd: RemoveNetworkCommand) -> None:
        await self._engine.remove_network(cmd.network)


class ReconcileNetworksCommandHandler(CommandHandler[ReconcileNetworksCommand, None]):
    """Recreating a compose container drops the attachments made at runtime; put them back."""

    def __init__(
        self, uow: IRuntimeUnitOfWork, engine: IContainerEngine, platform: Sequence[PlatformContainer]
    ) -> None:
        self._uow = uow
        self._engine = engine
        self._platform = platform

    async def handle(self, cmd: ReconcileNetworksCommand) -> None:
        existing = await self._engine.networks()
        async with self._uow:
            environments = await self._uow.environments.list_all()
        for environment in environments:
            if environment.network in existing:
                try:
                    await attach_platform(self._engine, environment.network, self._platform)
                except ContainerEngineFailed as error:
                    if error.status != 404:  # deleted a moment ago
                        raise


class ReportRuntimeCommandHandler(CommandHandler[ReportRuntimeCommand, None]):
    def __init__(self, uow: IRuntimeUnitOfWork, engine: IContainerEngine) -> None:
        self._uow = uow
        self._engine = engine

    async def handle(self, cmd: ReportRuntimeCommand) -> None:
        found: dict[ApplicationID, RuntimeStatus] = {}
        for container in await self._engine.application_containers():
            # Two containers during a rolling deploy: the running one counts.
            if found.get(container.application_id) is not RuntimeStatus.RUNNING:
                found[container.application_id] = container.status
        async with self._uow:
            for application in await self._uow.applications.list_all():
                status = found.get(application.id, RuntimeStatus.NONE)
                if status is not application.runtime_status:
                    application.report(status)
                    await self._uow.applications.update(application)
            await self._uow.commit()
