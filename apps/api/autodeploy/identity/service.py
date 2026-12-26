import asyncio
import hashlib
import hmac
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.core.config import get_config
from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.errors import ConflictError, ForbiddenError, RateLimitedError, UnauthorizedError
from autodeploy.identity.models import FailedLogin, Role, Session, User

SESSION_LIFETIME = timedelta(days=30)
LOGIN_WINDOW = timedelta(minutes=15)
MAX_FAILURES = {"email": 10, "ip": 50}

_hasher = PasswordHasher()
# Verified against when the account does not exist, so response time does not reveal which emails do.
_DUMMY_HASH = _hasher.hash(secrets.token_hex())


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def _verify(password_hash: str, password: str) -> bool:
    try:
        return await asyncio.to_thread(_hasher.verify, password_hash, password)
    except VerifyMismatchError:
        return False


async def setup_needed(session: AsyncSession) -> bool:
    return await session.scalar(select(User.id).limit(1)) is None


async def create_first_admin(session: AsyncSession, token: str, email: str, password: str) -> User:
    expected = get_config().setup_token
    if not expected or not hmac.compare_digest(expected.encode(), token.encode()):
        raise ForbiddenError("Setup token is not valid")
    # Serialise concurrent setups: only the first one may create an administrator.
    await session.execute(text("SELECT pg_advisory_xact_lock(1)"))
    if not await setup_needed(session):
        raise ConflictError("Setup is already complete")
    return await create_user(session, email, password, "admin")


async def create_user(session: AsyncSession, email: str, password: str, role: Role) -> User:
    if await session.scalar(select(User.id).where(User.email == email.lower())):
        raise ConflictError("A user with this email already exists")
    user = User(email=email.lower(), password_hash=await hash_password(password), role=role)
    session.add(user)
    await session.flush()
    return user


async def login(session: AsyncSession, email: str, password: str, ip: str) -> User:
    email = email.lower()
    subjects = {"email": f"email:{email}", "ip": f"ip:{ip}"}
    for kind, subject in subjects.items():
        failures = await session.scalar(
            select(func.count())
            .select_from(FailedLogin)
            .where(FailedLogin.subject == subject, FailedLogin.created_at > utcnow() - LOGIN_WINDOW)
        )
        if (failures or 0) >= MAX_FAILURES[kind]:
            raise RateLimitedError("Too many failed sign-ins. Try again in 15 minutes")
    user = await session.scalar(select(User).where(User.email == email))
    if not await _verify(user.password_hash if user else _DUMMY_HASH, password) or user is None:
        # Own transaction: the request's transaction rolls back with the error below.
        async with session_scope() as separate:
            separate.add_all(FailedLogin(subject=subject) for subject in subjects.values())
        raise UnauthorizedError("Email or password is incorrect")
    await session.execute(delete(FailedLogin).where(FailedLogin.subject == subjects["email"]))
    return user


async def start_session(session: AsyncSession, user: User) -> str:
    token = secrets.token_urlsafe(32)
    session.add(Session(token_hash=_digest(token), user_id=user.id, expires_at=utcnow() + SESSION_LIFETIME))
    return token


async def find_session(session: AsyncSession, token: str) -> Session | None:
    return await session.scalar(
        select(Session).where(Session.token_hash == _digest(token), Session.expires_at > utcnow())
    )


async def change_password(session: AsyncSession, user: User, current: str, new: str, keep: Session) -> None:
    if not await _verify(user.password_hash, current):
        raise ForbiddenError("Current password is incorrect")
    user.password_hash = await hash_password(new)
    await session.execute(delete(Session).where(Session.user_id == user.id, Session.id != keep.id))


async def ensure_other_admin(session: AsyncSession, user: User) -> None:
    # Lock the admin rows so two administrators cannot remove each other at the same time.
    admins = await session.scalars(select(User.id).where(User.role == "admin").with_for_update())
    if user.role == "admin" and set(admins) == {user.id}:
        raise ConflictError("This is the only administrator")


async def purge_expired(session: AsyncSession) -> None:
    await session.execute(delete(Session).where(Session.expires_at < utcnow()))
    await session.execute(delete(FailedLogin).where(FailedLogin.created_at < utcnow() - LOGIN_WINDOW))
