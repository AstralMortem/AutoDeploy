from datetime import datetime

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.identity.core.domain.entities import Session, User
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.ids import SessionID, UserID
from autodeploy.identity.core.domain.repository import (
    IFailedLoginRepository,
    ISessionRepository,
    IUserRepository,
)
from autodeploy.identity.core.domain.value_objects import Email, HashedPassword
from autodeploy.identity.infrastructure.orm import FailedLoginORM, SessionORM, UserORM
from autodeploy.shared.infrastructure.db.repository import BaseSARepository


def _user(model: UserORM) -> User:
    return User(
        id=UserID(model.id),
        email=Email(model.email),
        password=HashedPassword(model.password_hash),
        role=Role(model.role),
        created_at=model.created_at,
    )


class SAUserRepository(BaseSARepository[User, UserORM, UserID], IUserRepository):
    orm_model = UserORM

    def map_to_entity(self, model: UserORM) -> User:
        return _user(model)

    def update_model(self, model: UserORM, entity: User) -> None:
        model.email = entity.email.value
        model.password_hash = entity.password.value
        model.role = entity.role.value
        model.created_at = entity.created_at

    async def get_by_email(self, email: Email) -> User | None:
        return await self._first(select(UserORM).where(UserORM.email == email.value))

    async def list_all(self) -> list[User]:
        return await self._all(select(UserORM).order_by(UserORM.created_at))

    async def is_empty(self) -> bool:
        return not await self._exists(select(UserORM.id))

    async def lock_setup(self) -> None:
        await self._session.execute(text("SELECT pg_advisory_xact_lock(1)"))

    async def lock_admins(self) -> set[UserID]:
        query = select(UserORM.id).where(UserORM.role == Role.ADMIN.value).with_for_update()
        return {UserID(key) for key in await self._session.scalars(query)}


class SASessionRepository(BaseSARepository[Session, SessionORM, SessionID], ISessionRepository):
    orm_model = SessionORM

    def map_to_entity(self, model: SessionORM) -> Session:
        return Session(
            id=SessionID(model.id),
            token_hash=model.token_hash,
            user=_user(model.user),
            expires_at=model.expires_at,
        )

    def update_model(self, model: SessionORM, entity: Session) -> None:
        model.token_hash = entity.token_hash
        model.user_id = entity.user.id.value
        model.expires_at = entity.expires_at

    async def get_active(self, token_hash: str, now: datetime) -> Session | None:
        return await self._first(
            select(SessionORM).where(SessionORM.token_hash == token_hash, SessionORM.expires_at > now)
        )

    async def delete_by_id(self, id: SessionID) -> None:
        await self._session.execute(delete(SessionORM).where(SessionORM.id == id.value))

    async def delete_others(self, user_id: UserID, keep: SessionID) -> None:
        await self._session.execute(
            delete(SessionORM).where(SessionORM.user_id == user_id.value, SessionORM.id != keep.value)
        )

    async def purge(self, expired_before: datetime) -> None:
        await self._session.execute(delete(SessionORM).where(SessionORM.expires_at < expired_before))


class SAFailedLoginRepository(IFailedLoginRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def count(self, subject: str, since: datetime) -> int:
        query = (
            select(func.count())
            .select_from(FailedLoginORM)
            .where(FailedLoginORM.subject == subject, FailedLoginORM.created_at > since)
        )
        return await self._session.scalar(query) or 0

    async def add(self, subjects: list[str]) -> None:
        self._session.add_all(FailedLoginORM(subject=subject) for subject in subjects)

    async def clear(self, subject: str) -> None:
        await self._session.execute(delete(FailedLoginORM).where(FailedLoginORM.subject == subject))

    async def purge(self, before: datetime) -> None:
        await self._session.execute(delete(FailedLoginORM).where(FailedLoginORM.created_at < before))
