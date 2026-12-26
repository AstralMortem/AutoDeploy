from datetime import timedelta

from autodeploy.identity.core.application.commands import (
    ChangePasswordCommand,
    LoginCommand,
    LogoutCommand,
    PurgeSessionsCommand,
    SignedInResultDTO,
)
from autodeploy.identity.core.application.exceptions import (
    InvalidCredentials,
    NotSignedIn,
    TooManyLogins,
    UserNotFound,
    WrongPassword,
)
from autodeploy.identity.core.application.ports import IHasher, IIdentityUnitOfWork
from autodeploy.identity.core.application.queries import GetSessionQuery, SessionResultDTO, UserResultDTO
from autodeploy.identity.core.domain.entities import Session
from autodeploy.identity.core.domain.tokens import digest, new_token
from autodeploy.shared.core.application.handlers import CommandHandler, QueryHandler
from autodeploy.shared.core.domain import clock

LOGIN_WINDOW = timedelta(minutes=15)
MAX_FAILURES = {"email": 10, "ip": 50}


class GetSessionQueryHandler(QueryHandler[GetSessionQuery, SessionResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, query: GetSessionQuery) -> SessionResultDTO:
        if not query.token:
            raise NotSignedIn("Sign in first")
        async with self._uow:
            session = await self._uow.sessions.get_active(digest(query.token), clock.now())
        if session is None:
            raise NotSignedIn("Sign in first")
        return SessionResultDTO.from_entity(session)


class LoginCommandHandler(CommandHandler[LoginCommand, SignedInResultDTO]):
    def __init__(self, uow: IIdentityUnitOfWork, hasher: IHasher) -> None:
        self._uow = uow
        self._hasher = hasher

    async def handle(self, cmd: LoginCommand) -> SignedInResultDTO:
        subjects = {"email": f"email:{cmd.email}", "ip": f"ip:{cmd.ip}"}
        async with self._uow:
            await self._check_limits(subjects)
            user = await self._uow.users.get_by_email(cmd.email)
            valid = await self._hasher.verify(cmd.password, user.password if user else None)
            if user is None or not valid:
                await self._uow.failed_logins.add(list(subjects.values()))
                await self._uow.commit()  # the failure has to be kept although the request fails
                raise InvalidCredentials("Email or password is incorrect")
            await self._uow.failed_logins.clear(subjects["email"])
            token = new_token()
            await self._uow.sessions.add(Session.create(token=token, user=user))
            await self._uow.commit()
        return SignedInResultDTO(user=UserResultDTO.from_entity(user), token=token)

    async def _check_limits(self, subjects: dict[str, str]) -> None:
        since = clock.now() - LOGIN_WINDOW
        for kind, subject in subjects.items():
            if await self._uow.failed_logins.count(subject, since) >= MAX_FAILURES[kind]:
                raise TooManyLogins("Too many failed sign-ins. Try again in 15 minutes")


class LogoutCommandHandler(CommandHandler[LogoutCommand, None]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: LogoutCommand) -> None:
        async with self._uow:
            await self._uow.sessions.delete_by_id(cmd.session_id)
            await self._uow.commit()


class ChangePasswordCommandHandler(CommandHandler[ChangePasswordCommand, None]):
    def __init__(self, uow: IIdentityUnitOfWork, hasher: IHasher) -> None:
        self._uow = uow
        self._hasher = hasher

    async def handle(self, cmd: ChangePasswordCommand) -> None:
        async with self._uow:
            user = await self._uow.users.get(cmd.user_id)
            if user is None:
                raise UserNotFound("User not found")
            if not await self._hasher.verify(cmd.current, user.password):
                raise WrongPassword("Current password is incorrect")
            user.change_password(await self._hasher.hash(cmd.new))
            await self._uow.users.update(user)
            await self._uow.sessions.delete_others(user.id, keep=cmd.session_id)
            await self._uow.commit()


class PurgeSessionsCommandHandler(CommandHandler[PurgeSessionsCommand, None]):
    def __init__(self, uow: IIdentityUnitOfWork) -> None:
        self._uow = uow

    async def handle(self, cmd: PurgeSessionsCommand) -> None:
        now = clock.now()
        async with self._uow:
            await self._uow.sessions.purge(now)
            await self._uow.failed_logins.purge(now - LOGIN_WINDOW)
            await self._uow.commit()
