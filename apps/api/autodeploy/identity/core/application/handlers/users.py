from autodeploy.identity.core.application.commands import (
    ChangeRoleCommand,
    CreateUserCommand,
    DeleteUserCommand,
)
from autodeploy.identity.core.application.exceptions import LastAdmin, UserAlreadyExists, UserNotFound
from autodeploy.identity.core.application.ports import IHasher, IIdentityUnitOfWork
from autodeploy.identity.core.application.queries import ListUsersQuery, UserResultDTO
from autodeploy.identity.core.domain.entities import User
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.ids import UserID
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


async def _get_user(uow: IIdentityUnitOfWork, user_id: UserID) -> User:
    user = await uow.users.get(user_id)
    if user is None:
        raise UserNotFound("User not found")
    return user


async def _ensure_other_admin(uow: IIdentityUnitOfWork, user: User) -> None:
    if user.is_admin and await uow.users.lock_admins() == {user.id}:
        raise LastAdmin("This is the only administrator")


class ListUsersQueryHandler(QueryHandler[ListUsersQuery, list[UserResultDTO]]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListUsersQuery) -> list[UserResultDTO]:
        async with self._uow:
            return [UserResultDTO.from_entity(user) for user in await self._uow.users.list_all()]


class CreateUserCommandHandler(CommandHandler[CreateUserCommand, UserResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork, hasher: IHasher) -> None:
        self._uow = uow
        self._hasher = hasher

    async def handle(self, cmd: CreateUserCommand) -> UserResultDTO:
        async with self._uow:
            if await self._uow.users.get_by_email(cmd.email):
                raise UserAlreadyExists("A user with this email already exists")
            user = User.create(email=cmd.email, password=await self._hasher.hash(cmd.password), role=cmd.role)
            await self._uow.users.add(user)
            await self._uow.commit()
        return UserResultDTO.from_entity(user)


class ChangeRoleCommandHandler(CommandHandler[ChangeRoleCommand, UserResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: ChangeRoleCommand) -> UserResultDTO:
        async with self._uow:
            user = await _get_user(self._uow, cmd.user_id)
            if cmd.role is not Role.ADMIN:
                await _ensure_other_admin(self._uow, user)
            user.change_role(cmd.role)
            await self._uow.users.update(user)
            await self._uow.commit()
        return UserResultDTO.from_entity(user)


class DeleteUserCommandHandler(CommandHandler[DeleteUserCommand, None]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: DeleteUserCommand) -> None:
        async with self._uow:
            user = await _get_user(self._uow, cmd.user_id)
            await _ensure_other_admin(self._uow, user)
            await self._uow.users.delete(user)
            await self._uow.commit()
