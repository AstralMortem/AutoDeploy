"""One class per shared service. Every method is idempotent: jobs may run twice."""

from functools import lru_cache
from typing import Any

import asyncpg  # type: ignore[import-untyped]
import httpx
from redis.asyncio import Redis

from autodeploy.resources.core.application.ports import IServiceProvider, Providers
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.infrastructure.config import get_config


class Postgres(IServiceProvider):
    host, container, variable = "postgres", "ad-postgres", "DATABASE_URL"
    schemes: tuple[str, ...] = ("postgresql", "postgresql+asyncpg", "postgresql+psycopg", "postgres")

    def __init__(self, admin_url: str) -> None:
        self._admin_url = admin_url

    async def _connect(self) -> Any:
        return await asyncpg.connect(self._admin_url, timeout=5)

    async def provision(self, name: str, password: str) -> None:
        # DDL takes no parameters. `name` is r_<hex> and the password URL-safe base64: no quotes in either.
        connection = await self._connect()
        try:
            exists = await connection.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", name)
            verb = "ALTER" if exists else "CREATE"
            await connection.execute(
                f"{verb} ROLE {name} LOGIN PASSWORD '{password}' "
                "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 50"
            )
            if not await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name):
                await connection.execute(f"CREATE DATABASE {name} OWNER {name}")
            await connection.execute(f"REVOKE ALL ON DATABASE {name} FROM PUBLIC")
            await connection.execute("REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC")
        finally:
            await connection.close()

    async def remove(self, name: str) -> None:
        connection = await self._connect()
        try:
            await connection.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            await connection.execute(f"DROP ROLE IF EXISTS {name}")
        finally:
            await connection.close()

    async def usage(self, name: str) -> dict[str, Any]:
        connection = await self._connect()
        try:
            row = await connection.fetchrow(
                "SELECT pg_database_size($1::text) AS bytes, "
                "(SELECT count(*) FROM pg_stat_activity WHERE datname = $1::text) AS connections",
                name,
            )
            return dict(row) if row else {}
        finally:
            await connection.close()

    async def ping(self) -> None:
        await (await self._connect()).close()

    def variables(self, variable: str, scheme: str, name: str, password: str) -> dict[str, str]:
        return {variable: f"{scheme}://{name}:{password}@{self.host}:5432/{name}"}


class RedisProvider(IServiceProvider):
    host, container, variable = "redis", "ad-redis", "REDIS_URL"
    schemes: tuple[str, ...] = ("redis",)

    def __init__(self, admin_url: str) -> None:
        self._admin_url = admin_url

    def _client(self, database: int = 0) -> Redis:
        return Redis.from_url(self._admin_url, db=database, socket_timeout=10, socket_connect_timeout=5)

    async def provision(self, name: str, password: str) -> None:
        async with self._client() as client:
            # Own keys and channels only. INFO is "dangerous" but many clients need it to connect.
            # PSUBSCRIBE needs a rule equal to its pattern, so the ones Celery uses are listed.
            celery = [f"&{name}:/0.{it}" for it in ("celery.pidbox", "celeryev/worker.*", "celeryev/*")]
            await client.execute_command(
                *("ACL", "SETUSER", name, "reset", "on", f">{password}"),
                *(f"~{name}:*", f"&{name}:*", *celery, "+@all", "-@admin", "-@dangerous", "+info"),
            )
            await client.execute_command("ACL", "SAVE")

    async def remove(self, name: str) -> None:
        async with self._client() as client:
            await client.execute_command("ACL", "DELUSER", name)
            await client.execute_command("ACL", "SAVE")
            databases = {int(key[2:]) for key in await client.info("keyspace")}
        for database in databases:
            async with self._client(database) as client:
                async for key in client.scan_iter(f"{name}:*", count=1000):
                    await client.unlink(key)

    async def usage(self, name: str) -> dict[str, Any]:
        # shortcut: per-prefix memory needs a full keyspace scan, so only the service total is reported.
        async with self._client() as client:
            return {"service_bytes": (await client.info("memory"))["used_memory"]}

    async def ping(self) -> None:
        async with self._client() as client:
            await client.execute_command("PING")

    def variables(self, variable: str, scheme: str, name: str, password: str) -> dict[str, str]:
        prefix = f"{variable.removesuffix('_URL')}_KEY_PREFIX"
        return {variable: f"{scheme}://{name}:{password}@{self.host}:6379/0", prefix: f"{name}:"}


class RabbitMQ(IServiceProvider):
    host, container, variable = "rabbitmq", "ad-rabbitmq", "CELERY_BROKER_URL"
    schemes: tuple[str, ...] = ("amqp",)

    def __init__(self, admin_url: str) -> None:
        self._admin_url = admin_url

    async def _call(self, method: str, path: str, **options: Any) -> httpx.Response:
        async with httpx.AsyncClient(base_url=self._admin_url, timeout=15) as http:
            response = await http.request(method, f"/api{path}", **options)
        if not (method == "DELETE" and response.status_code == 404):
            response.raise_for_status()
        return response

    async def provision(self, name: str, password: str) -> None:
        await self._call("PUT", f"/vhosts/{name}")
        await self._call("PUT", f"/users/{name}", json={"password": password, "tags": ""})
        everything = {"configure": ".*", "write": ".*", "read": ".*"}
        await self._call("PUT", f"/permissions/{name}/{name}", json=everything)

    async def remove(self, name: str) -> None:
        await self._call("DELETE", f"/vhosts/{name}")
        await self._call("DELETE", f"/users/{name}")

    async def usage(self, name: str) -> dict[str, Any]:
        vhost = (await self._call("GET", f"/vhosts/{name}")).json()
        return {"messages": vhost.get("messages", 0)}

    async def ping(self) -> None:
        await self._call("GET", "/health/checks/local-alarms")

    def variables(self, variable: str, scheme: str, name: str, password: str) -> dict[str, str]:
        return {variable: f"{scheme}://{name}:{password}@{self.host}:5672/{name}"}


@lru_cache
def get_providers() -> Providers:
    config = get_config()
    return {
        ResourceKind.POSTGRES: Postgres(config.postgres_admin_url.get_secret_value()),
        ResourceKind.REDIS: RedisProvider(config.redis_admin_url.get_secret_value()),
        ResourceKind.RABBITMQ: RabbitMQ(config.rabbitmq_admin_url.get_secret_value()),
    }
