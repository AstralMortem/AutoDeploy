from datetime import datetime, timedelta

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.identity.core.domain.entities import ApiToken, Session, User
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.ids import ApiTokenID, SessionID, UserID
from autodeploy.identity.core.domain.repository import (
    IApiTokenRepository,
    IFailedLoginRepository,
    ISessionRepository,
    IUserRepository,
)
from autodeploy.identity.core.domain.value_objects import Email, HashedPassword
from autodeploy.identity.infrastructure.orm import ApiTokenORM, FailedLoginORM, SessionORM, UserORM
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


class SAApiTokenRepository(BaseSARepository[ApiToken, ApiTokenORM, ApiTokenID], IApiTokenRepository):
    orm_model = ApiTokenORM

    def map_to_entity(self, model: ApiTokenORM) -> ApiToken:
        return ApiToken(
            id=ApiTokenID(model.id),
            name=model.name,
            token_hash=model.token_hash,
            user=_user(model.user),
            read_only=model.read_only,
            expires_at=model.expires_at,
            last_used_at=model.last_used_at,
            created_at=model.created_at,
        )

    def update_model(self, model: ApiTokenORM, entity: ApiToken) -> None:
        model.name = entity.name
        model.token_hash = entity.token_hash
        model.user_id = entity.user.id.value
        model.read_only = entity.read_only
        model.expires_at = entity.expires_at
        model.last_used_at = entity.last_used_at
        model.created_at = entity.created_at

    async def get_active(self, token_hash: str, now: datetime) -> ApiToken | None:
        return await self._first(
            select(ApiTokenORM).where(
                ApiTokenORM.token_hash == token_hash,
                or_(ApiTokenORM.expires_at.is_(None), ApiTokenORM.expires_at > now),
            )
        )

    async def list_by_user(self, user_id: UserID) -> list[ApiToken]:
        return await self._all(
            select(ApiTokenORM).where(ApiTokenORM.user_id == user_id.value).order_by(ApiTokenORM.id)
        )

    async def mark_used(self, id: ApiTokenID, now: datetime) -> None:
        """At most one write a minute, however many requests a token makes."""
        used = ApiTokenORM.last_used_at
        await self._session.execute(
            update(ApiTokenORM)
            .where(ApiTokenORM.id == id.value, or_(used.is_(None), used < now - timedelta(minutes=1)))
            .values(last_used_at=now)
        )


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
