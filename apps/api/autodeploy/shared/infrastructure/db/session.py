from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from autodeploy.shared.infrastructure.config import get_config


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(get_config().database_url, pool_size=5, max_overflow=10, pool_pre_ping=True)


def new_session() -> AsyncSession:
    return async_sessionmaker(get_engine(), expire_on_commit=False)()


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """One transaction: commits on success, rolls back on any error."""
    async with new_session() as session, session.begin():
        yield session


async def ping() -> None:
    async with session_scope() as session:
        await session.execute(text("SELECT 1"))
