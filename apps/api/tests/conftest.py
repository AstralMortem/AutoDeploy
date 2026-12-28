import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator
from functools import cache
from pathlib import Path

SERVER = "postgresql://postgres:test@127.0.0.1:55432"
# One database per pytest-xdist process, so test files can run side by side.
DATABASE = f"test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
os.environ["DATABASE_URL"] = f"{SERVER.replace('postgresql', 'postgresql+asyncpg')}/{DATABASE}"
os.environ["SECRET_KEY"] = "A" * 43 + "="
os.environ["POSTGRES_ADMIN_URL"] = f"{SERVER}/postgres"
os.environ["REDIS_ADMIN_URL"] = "redis://default:test@127.0.0.1:56379"
os.environ["RABBITMQ_ADMIN_URL"] = "http://admin:test@127.0.0.1:55673"
os.environ["SETUP_TOKEN"] = "setup-token"

import asyncpg
import httpx
import pytest
from sqlalchemy import text

from autodeploy.main import create_app
from autodeploy.models import BaseORM
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.db.session import get_engine

build_app = cache(create_app)  # generating the MCP tools takes 0.4 s
ADMIN = {"email": "admin@example.com", "password": "correct horse battery"}


@pytest.fixture(scope="session", autouse=True)
def schema() -> None:
    """Migrations, not create_all, so the tests also prove the migrations are complete."""

    async def reset() -> None:
        connection = await asyncpg.connect(f"{SERVER}/postgres")
        await connection.execute(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)")
        await connection.execute(f"CREATE DATABASE {DATABASE}")
        await connection.close()

    asyncio.run(reset())
    root = Path(__file__).parents[1]
    for command in (["upgrade", "head"], ["check"]):
        subprocess.run([sys.executable, "-m", "alembic", *command], cwd=root, check=True)


@pytest.fixture(autouse=True)
async def clean(schema: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_config(), "traefik_dir", tmp_path)
    async with get_engine().begin() as connection:
        tables = ", ".join(table.name for table in BaseORM.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
async def anonymous() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=build_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://panel.test") as client:
        yield client


@pytest.fixture
async def client(anonymous: httpx.AsyncClient) -> httpx.AsyncClient:
    """Signed in as the first administrator."""
    response = await anonymous.post("/api/v1/setup", json={"token": "setup-token", **ADMIN})
    assert response.status_code == 201, response.text
    return anonymous
