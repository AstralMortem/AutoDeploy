from autodeploy.operations.core.application.commands import CheckAlertsCommand, CheckCertificatesCommand
from autodeploy.operations.core.application.ports import ICertificateProbe, IOperationsUnitOfWork
from autodeploy.operations.core.application.services import alert_settings, remind, set_alert
from autodeploy.projects.core.domain.enums import RuntimeStatus
from autodeploy.resources.core.domain.settings import ServicesStatus
from autodeploy.runtime.core.domain.settings import ServerStatus
from autodeploy.shared.core.application.handlers import CommandHandler


class CheckAlertsCommandHandler(CommandHandler[CheckAlertsCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CheckAlertsCommand) -> None:
        async with self._uow:
            await self._check_disk()
            await self._check_services()
            await self._check_applications()
            await remind(self._uow)
            await self._uow.commit()

    async def _check_disk(self) -> None:
        if server := await self._uow.settings.get(ServerStatus):
            percent = round(100 * server.disk_used / server.disk_total)
            limit = (await alert_settings(self._uow)).disk_percent
            problem = f"{percent}% used" if percent >= limit else None
            await set_alert(self._uow, "disk", problem, "The disk is almost full", "/infrastructure")

    async def _check_services(self) -> None:
        if services := await self._uow.settings.get(ServicesStatus):
            for kind, status in services.services.items():
                problem = status.error if status.installed and not status.healthy else None
                await set_alert(
                    self._uow, f"service:{kind}", problem, f"{kind} is not healthy", "/infrastructure"
                )

    async def _check_applications(self) -> None:
        crashing = {
            f"app:{item.id}": item
            for item in await self._uow.applications.list_with_status(RuntimeStatus.CRASHING)
        }
        for key in crashing.keys() | await self._uow.events.list_open_keys("app:"):
            application = crashing.get(key)
            name = application.label if application else ""
            problem = "Its container keeps restarting. See its logs." if application else None
            link = f"/applications/{key.removeprefix('app:')}"
            await set_alert(self._uow, key, problem, f"{name} is crashing", link)


class CheckCertificatesCommandHandler(CommandHandler[CheckCertificatesCommand, None]):
    def __init__(self, uow: IOperationsUnitOfWork, probe: ICertificateProbe) -> None:
        self._uow = uow
        self._probe = probe

    async def handle(self, cmd: CheckCertificatesCommand) -> None:
        async with self._uow:
            domains = await self._uow.domains.list_with_certificate()
            open_keys = await self._uow.events.list_open_keys("tls:")
        problems = {
            f"tls:{domain.hostname}": await self._probe.problem(domain.hostname) for domain in domains
        }
        async with self._uow:
            for key in problems.keys() | open_keys:
                title = f"Certificate problem: {key.removeprefix('tls:')}"
                await set_alert(self._uow, key, problems.get(key), title)
            await self._uow.commit()
