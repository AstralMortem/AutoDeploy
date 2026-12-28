from autodeploy.identity.core.application.commands import (
    CreateApiTokenCommand,
    CreatedApiTokenResultDTO,
    DeleteApiTokenCommand,
    UseApiTokenCommand,
)
from autodeploy.identity.core.application.exceptions import ApiTokenNotFound, InvalidApiToken, UserNotFound
from autodeploy.identity.core.application.ports import IIdentityUnitOfWork
from autodeploy.identity.core.application.queries import ApiTokenResultDTO, ListApiTokensQuery
from autodeploy.identity.core.domain.entities import ApiToken
from autodeploy.identity.core.domain.tokens import digest, new_token
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.domain import clock

PREFIX = "ad_"  # lets people and secret scanners recognise a leaked token


class ListApiTokensQueryHandler(QueryHandler[ListApiTokensQuery, list[ApiTokenResultDTO]]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListApiTokensQuery) -> list[ApiTokenResultDTO]:
        async with self._uow:
            tokens = await self._uow.api_tokens.list_by_user(query.user_id)
        return [ApiTokenResultDTO.from_entity(token) for token in tokens]


class CreateApiTokenCommandHandler(CommandHandler[CreateApiTokenCommand, CreatedApiTokenResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: CreateApiTokenCommand) -> CreatedApiTokenResultDTO:
        plain = PREFIX + new_token()
        async with self._uow:
            user = await self._uow.users.get(cmd.user_id)
            if user is None:
                raise UserNotFound("User not found")
            token = ApiToken.create(
                name=cmd.name, token=plain, user=user, read_only=cmd.read_only, lifetime=cmd.lifetime
            )
            await self._uow.api_tokens.add(token)
            await self._uow.commit()
        return CreatedApiTokenResultDTO(details=ApiTokenResultDTO.from_entity(token), token=plain)


class UseApiTokenCommandHandler(CommandHandler[UseApiTokenCommand, ApiTokenResultDTO]):
    """Who a token belongs to. A command, because it remembers when the token was last used."""

    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: UseApiTokenCommand) -> ApiTokenResultDTO:
        now = clock.now()
        async with self._uow:
            token = await self._uow.api_tokens.get_active(digest(cmd.token), now)
            if token is None:
                raise InvalidApiToken("The API token is not valid or has expired")
            await self._uow.api_tokens.mark_used(token.id, now)
            await self._uow.commit()
        return ApiTokenResultDTO.from_entity(token)


class DeleteApiTokenCommandHandler(CommandHandler[DeleteApiTokenCommand, None]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteApiTokenCommand) -> None:
        async with self._uow:
            token = await self._uow.api_tokens.get(cmd.token_id)
            if token is None or token.user.id != cmd.user_id:
                raise ApiTokenNotFound("API token not found")
            await self._uow.api_tokens.delete(token)
            await self._uow.commit()
