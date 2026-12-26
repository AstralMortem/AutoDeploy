from autodeploy.networking.core.application.commands import (
    ConnectCloudflareCommand,
    DisconnectCloudflareCommand,
)
from autodeploy.networking.core.application.ports import IDnsProvider
from autodeploy.networking.core.application.queries import CloudflareStatusDTO, GetCloudflareStatusQuery
from autodeploy.networking.core.domain.settings import CloudflareAccount
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.application.ports.uow import IUnitOfWork


class GetCloudflareStatusQueryHandler(QueryHandler[GetCloudflareStatusQuery, CloudflareStatusDTO]):
    def __init__(self, uow: IUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetCloudflareStatusQuery) -> CloudflareStatusDTO:
        async with self._uow:
            account = await self._uow.settings.get(CloudflareAccount)
        return CloudflareStatusDTO(
            connected=account is not None, proxied=account is not None and account.proxied
        )


class ConnectCloudflareCommandHandler(CommandHandler[ConnectCloudflareCommand, None]):
    def __init__(self, uow: IUnitOfWork, dns: IDnsProvider, cipher: ICipher) -> None:
        self._uow = uow
        self._dns = dns
        self._cipher = cipher

    async def handle(self, cmd: ConnectCloudflareCommand) -> None:
        await self._dns.check_token(cmd.token)
        async with self._uow:
            await self._uow.settings.put(
                CloudflareAccount(token=self._cipher.encrypt(cmd.token), proxied=cmd.proxied)
            )
            await self._uow.commit()


class DisconnectCloudflareCommandHandler(CommandHandler[DisconnectCloudflareCommand, None]):
    def __init__(self, uow: IUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DisconnectCloudflareCommand) -> None:
        async with self._uow:
            await self._uow.settings.delete(CloudflareAccount)
            await self._uow.commit()
