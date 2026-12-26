from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.networking.core.application.commands import (
    AddDomainCommand,
    CleanUpDomainCommand,
    RemoveDomainCommand,
    SetUpDomainCommand,
    VerifyPendingDomainsCommand,
)
from autodeploy.networking.core.application.exceptions import DomainNotFound
from autodeploy.networking.core.application.ports import (
    IDnsProvider,
    IDomainVerifier,
    INetworkingUnitOfWork,
)
from autodeploy.networking.core.application.queries import DomainResultDTO, ListDomainsQuery
from autodeploy.networking.core.application.services import RouteSync, add_domain, remove_domain
from autodeploy.networking.core.domain.entities import Domain
from autodeploy.networking.core.domain.settings import CloudflareAccount
from autodeploy.projects.core.application.services import get_application
from autodeploy.shared.core.application.exceptions import ApplicationError
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


class ListDomainsQueryHandler(QueryHandler[ListDomainsQuery, list[DomainResultDTO]]):
    def __init__(self, uow: INetworkingUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListDomainsQuery) -> list[DomainResultDTO]:
        async with self._uow:
            await get_application(self._uow, query.application_id)
            domains = await self._uow.domains.list_for(query.application_id)
        return [DomainResultDTO.from_entity(domain) for domain in domains]


class AddDomainCommandHandler(CommandHandler[AddDomainCommand, DomainResultDTO]):
    def __init__(self, uow: INetworkingUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: AddDomainCommand) -> DomainResultDTO:
        async with self._uow:
            application = await get_application(self._uow, cmd.application_id)
            domain = await add_domain(self._uow, application, cmd.hostname, cmd.https)
            await self._uow.commit()
        return DomainResultDTO.from_entity(domain)


class RemoveDomainCommandHandler(CommandHandler[RemoveDomainCommand, None]):
    def __init__(self, uow: INetworkingUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RemoveDomainCommand) -> None:
        async with self._uow:
            domain = await self._uow.domains.get(cmd.domain_id)
            if domain is None:
                raise DomainNotFound("Domain not found")
            await remove_domain(self._uow, domain)
            await self._uow.commit()


class _DomainChecks:
    """DNS and HTTP take seconds, so no transaction stays open meanwhile: each result is stored in
    one of its own, on a row that may be gone by then."""

    def __init__(self, uow: INetworkingUnitOfWork, verifier: IDomainVerifier, routes: RouteSync) -> None:
        self._uow = uow
        self._verifier = verifier
        self._routes = routes

    async def _verify(self, domain: Domain, settings: PlatformSettings) -> None:
        problem = await self._verifier.check(domain.hostname, settings.server_ip)
        async with self._uow:
            current = await self._uow.domains.get(domain.id)
            if current is None:
                return
            current.report(problem)
            await self._uow.domains.update(current)
            await self._uow.commit()
        if not problem:
            await self._routes.sync(domain.application_id)


class SetUpDomainCommandHandler(_DomainChecks, CommandHandler[SetUpDomainCommand, None]):
    def __init__(
        self,
        uow: INetworkingUnitOfWork,
        verifier: IDomainVerifier,
        routes: RouteSync,
        dns: IDnsProvider,
    ) -> None:
        super().__init__(uow, verifier, routes)
        self._dns = dns

    async def handle(self, cmd: SetUpDomainCommand) -> None:
        async with self._uow:
            domain = await self._uow.domains.get(cmd.domain_id)
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
            account = await self._uow.settings.get(CloudflareAccount)
        if domain is None:
            return
        await self._routes.sync(domain.application_id)  # plain HTTP right away, which verification needs
        if account and settings.server_ip and domain.record is None:
            if not await self._create_record(domain, account, settings.server_ip):
                return
        await self._verify(domain, settings)

    async def _create_record(self, domain: Domain, account: CloudflareAccount, address: str) -> bool:
        problem = record = None
        try:
            record = await self._dns.create_record(account, domain.hostname, address)
        except ApplicationError as error:
            problem = str(error)
        async with self._uow:
            if current := await self._uow.domains.get(domain.id):
                if record:
                    current.own_record(record)
                if problem:
                    current.explain(problem)
                await self._uow.domains.update(current)
                await self._uow.commit()
        return problem is None


class VerifyPendingDomainsCommandHandler(_DomainChecks, CommandHandler[VerifyPendingDomainsCommand, None]):
    async def handle(self, cmd: VerifyPendingDomainsCommand) -> None:
        async with self._uow:
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
            pending = await self._uow.domains.list_unverified()
        for domain in pending:
            await self._verify(domain, settings)


class CleanUpDomainCommandHandler(CommandHandler[CleanUpDomainCommand, None]):
    def __init__(self, uow: INetworkingUnitOfWork, routes: RouteSync, dns: IDnsProvider) -> None:
        self._uow = uow
        self._routes = routes
        self._dns = dns

    async def handle(self, cmd: CleanUpDomainCommand) -> None:
        await self._routes.sync(cmd.application_id)
        async with self._uow:
            account = await self._uow.settings.get(CloudflareAccount)
        if account and cmd.record:
            await self._dns.delete_record(account, cmd.record)
