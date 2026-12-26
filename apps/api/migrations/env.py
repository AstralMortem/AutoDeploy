import asyncio

from alembic import context
from sqlalchemy import Connection

from autodeploy.core.db import get_engine
from autodeploy.models import Base


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    async with get_engine().connect() as connection:
        await connection.run_sync(run)
        await connection.commit()


asyncio.run(main())
