from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID, uuid7

from fastapi import Depends
from sqlalchemy import DateTime, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from autodeploy.core.config import get_config
from autodeploy.core.errors import NotFoundError


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB, list[Any]: JSONB}  # noqa: RUF012


class Entity(Base):
    """UUIDv7 key (sorts by creation time) and creation timestamp."""

    __abstract__ = True

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(get_config().database_url, pool_size=5, max_overflow=10, pool_pre_ping=True)


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """One transaction: commits on success, rolls back on any error."""
    async with async_sessionmaker(get_engine(), expire_on_commit=False)() as session, session.begin():
        yield session


async def _request_session() -> AsyncIterator[AsyncSession]:
    async with session_scope() as session:
        yield session


# scope="function": commit before the response is sent, so a client never sees success for a failed commit.
Db = Annotated[AsyncSession, Depends(_request_session, scope="function")]


async def get_or_404[T: Base](session: AsyncSession, model: type[T], key: object) -> T:
    row = await session.get(model, key)
    if row is None:
        raise NotFoundError(f"{model.__name__} not found")
    return row
