import asyncio

from alembic import context
from sqlalchemy import Connection

from autodeploy.models import BaseORM
from autodeploy.shared.infrastructure.db.session import get_engine


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=BaseORM.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    async with get_engine().connect() as connection:
        await connection.run_sync(run)
        await connection.commit()


asyncio.run(main())
