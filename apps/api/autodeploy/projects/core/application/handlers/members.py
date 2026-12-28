"""Who works on a project. Administrators see every project without being members."""

from autodeploy.identity.core.application.exceptions import UserNotFound
from autodeploy.identity.core.domain.ids import UserID
from autodeploy.projects.core.application.commands import RemoveMemberCommand, SetMemberCommand
from autodeploy.projects.core.application.handlers.projects import get_project
from autodeploy.projects.core.application.ports import IProjectsUnitOfWork
from autodeploy.projects.core.application.queries import ListMembersQuery, MemberDTO
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler


class ListMembersQueryHandler(QueryHandler[ListMembersQuery, list[MemberDTO]]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: ListMembersQuery) -> list[MemberDTO]:
        async with self._uow:
            levels = await self._uow.project_members.list_for(query.project_id)
            users = await self._uow.users.list_all()
        return [
            MemberDTO(user_id=user.id.value, email=str(user.email), level=levels[user.id.value])
            for user in users
            if user.id.value in levels
        ]


class SetMemberCommandHandler(CommandHandler[SetMemberCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: SetMemberCommand) -> None:
        async with self._uow:
            project = await get_project(self._uow, cmd.project_id)
            if await self._uow.users.get(UserID(cmd.user_id)) is None:
                raise UserNotFound("User not found")
            await self._uow.project_members.put(project.id, cmd.user_id, cmd.level)
            await self._uow.commit()


class RemoveMemberCommandHandler(CommandHandler[RemoveMemberCommand, None]):
    def __init__(self, uow: IProjectsUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: RemoveMemberCommand) -> None:
        async with self._uow:
            await self._uow.project_members.remove(cmd.project_id, cmd.user_id)
            await self._uow.commit()
