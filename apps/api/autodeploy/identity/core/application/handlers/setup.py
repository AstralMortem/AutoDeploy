import hmac

from autodeploy.identity.core.application.commands import RunSetupCommand, SignedInResultDTO
from autodeploy.identity.core.application.exceptions import AlreadySetUp, InvalidSetupToken
from autodeploy.identity.core.application.ports import IHasher, IIdentityUnitOfWork
from autodeploy.identity.core.application.queries import (
    GetSetupStateQuery,
    SetupStateResultDTO,
    UserResultDTO,
)
from autodeploy.identity.core.domain.entities import Session, User
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.identity.core.domain.tokens import new_token
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


class GetSetupStateQueryHandler(QueryHandler[GetSetupStateQuery, SetupStateResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetSetupStateQuery) -> SetupStateResultDTO:
        async with self._uow:
            settings = await self._uow.settings.get(PlatformSettings) or PlatformSettings()
            return SetupStateResultDTO(
                needed=await self._uow.users.is_empty(), platform_name=settings.platform_name
            )


class RunSetupCommandHandler(CommandHandler[RunSetupCommand, SignedInResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork, hasher: IHasher, setup_token: str) -> None:
        self._uow = uow
        self._hasher = hasher
        self._setup_token = setup_token

    async def handle(self, cmd: RunSetupCommand) -> SignedInResultDTO:
        self._verify_token(cmd.setup_token)
        async with self._uow:
            await self._uow.users.lock_setup()
            if not await self._uow.users.is_empty():
                raise AlreadySetUp("Setup is already complete")
            user = User.create(
                email=cmd.email, password=await self._hasher.hash(cmd.password), role=Role.ADMIN
            )
            await self._uow.users.add(user)
            await self._uow.settings.put(PlatformSettings(platform_name=cmd.platform_name))
            token = new_token()
            await self._uow.sessions.add(Session.create(token=token, user=user))
            await self._uow.commit()
        return SignedInResultDTO(user=UserResultDTO.from_entity(user), token=token)

    def _verify_token(self, token: str) -> None:
        if not self._setup_token or not hmac.compare_digest(self._setup_token.encode(), token.encode()):
            raise InvalidSetupToken("Setup token is not valid")
