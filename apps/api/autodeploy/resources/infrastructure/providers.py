"""One class per shared service. Every method is idempotent: jobs may run twice."""

import asyncio
from collections.abc import Awaitable, Callable
from functools import lru_cache, partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import asyncpg  # type: ignore[import-untyped]
import httpx
from redis.asyncio import Redis

from autodeploy.resources.core.application.ports import Databases, IDatabase, IServiceProvider, Providers
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.application.exceptions import UpstreamFailed
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.process import dump_postgres, run

COPY_SECONDS = 6 * 3600  # a server that stops answering would keep the copy waiting forever


async def _swap(
    old: Path,
    keep: Callable[[Path], Awaitable[None]],
    fill: Callable[[], Awaitable[None]],
    put_back: Callable[[Path], Awaitable[None]],
) -> None:
    """Fill a database that has to be emptied for it. `old` stays only when putting it back failed."""
    if not old.exists():  # otherwise an earlier try was interrupted, and the database is not the old one
        part = old.with_name(f"{old.name}.part")
        try:
            await keep(part)
            part.rename(old)
        finally:
            part.unlink(missing_ok=True)
    try:
        await fill()
    except Exception:
        await put_back(old)
        old.unlink()
        raise
    old.unlink()


async def _outside(image: str, script: str, env: dict[str, str], target: Path) -> None:
    """Run a tool where the internet can be reached: the shared services have no way out."""
    name = f"ad-copy-{uuid4().hex[:12]}"
    options = ("--name", name, "--add-host", "host.docker.internal:host-gateway", "--entrypoint", "sh")
    names = [part for variable in env for part in ("-e", variable)]  # the values stay out of the arguments
    with target.open("wb") as file:
        try:
            async with asyncio.timeout(COPY_SECONDS):
                try:
                    await run(
                        "docker", "run", "--rm", *options, *names, image, "-c", script, stdout=file, env=env
                    )
                except asyncio.CancelledError:
                    await asyncio.shield(run("docker", "rm", "-f", name))
                    raise
        except TimeoutError:
            raise UpstreamFailed("The other server did not finish in time") from None


class Postgres(IDatabase):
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

    async def dump(self, name: str, target: Path) -> None:
        await dump_postgres(self.container, "postgres", name, target)

    async def restore(self, name: str, source: Path, old: Path) -> None:
        await self._replace(name, source, "-U", "postgres")

    async def fetch(self, url: str, target: Path) -> None:
        env = {"SOURCE": url, "PGCONNECT_TIMEOUT": "15"}
        await _outside("postgres:18-alpine", 'pg_dump -Fc -d "$SOURCE"', env, target)

    async def load(self, name: str, password: str, source: Path, old: Path) -> None:
        # Inside the container nobody needs a password.
        options = ("--no-owner", "--no-acl", "--no-publications", "--no-subscriptions")
        await self._replace(name, source, "-U", name, *options)

    async def _replace(self, name: str, source: Path, *options: str) -> None:
        new = f"{name}_new"
        await self._sql(f"DROP DATABASE IF EXISTS {new} WITH (FORCE)", f"CREATE DATABASE {new} OWNER {name}")
        command = ("pg_restore", *options, "--exit-on-error", "--single-transaction", "-d", new)
        try:
            with source.open("rb") as file:
                await run("docker", "exec", "-i", self.container, *command, stdin=file)
        except UpstreamFailed:
            await self._sql(f"DROP DATABASE {new} WITH (FORCE)")
            raise
        await self._sql(
            f"DROP DATABASE IF EXISTS {name} WITH (FORCE)", f"ALTER DATABASE {new} RENAME TO {name}"
        )

    async def _sql(self, *statements: str) -> None:
        options = [part for statement in statements for part in ("-c", statement)]
        await run(
            *("docker", "exec", self.container, "psql", "-qU", "postgres", "-v", "ON_ERROR_STOP=1", *options)
        )


# Without the binary mode, a line of the dump such as `system rm -rf /` is a command for a shell.
_MYSQL_LOAD = "mysql --binary-mode -uroot"
_MYSQL_DUMP = "--single-transaction --routines --triggers --no-tablespaces --set-gtid-purged=OFF"
# Outside the rows: whoever defined a view or trigger there does not exist here, and MySQL lacks
# the default collation and one mode of MariaDB.
_MYSQL_CLEAN = (
    r"/^INSERT INTO /!{s/DEFINER=`[^`]*`@`[^`]*`//g; s/utf8mb4_uca1400_[a-z0-9_]+/utf8mb4_0900_ai_ci/g;"
    r"s/NO_AUTO_CREATE_USER,?//g}"
)


class MySQL(IDatabase):
    """Its administrator can only log in inside the container, so everything runs there."""

    host, variable = "mysql", "DATABASE_URL"
    schemes: tuple[str, ...] = ("mysql", "mysql+pymysql", "mysql+aiomysql", "mysql+asyncmy", "mysql2")

    def __init__(self, container: str) -> None:
        self.container = container

    async def _shell(self, script: str, **options: Any) -> bytes:
        # The password comes from the container's own environment, never from an argument.
        script = f'set -eo pipefail; export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; {script}'
        return await run("docker", "exec", "-i", self.container, "bash", "-c", script, **options)

    async def _sql(self, statements: str) -> bytes:
        return await self._shell("mysql -uroot -N", stdin=statements.encode())

    async def provision(self, name: str, password: str) -> None:
        # `name` is r_<hex> and the password URL-safe base64: no quotes in either. _ matches any letter here.
        pattern = name.replace("_", r"\_")
        await self._sql(f"""
            CREATE DATABASE IF NOT EXISTS {name};
            CREATE USER IF NOT EXISTS '{name}'@'%';
            ALTER USER '{name}'@'%' IDENTIFIED BY '{password}' WITH MAX_USER_CONNECTIONS 50;
            GRANT ALL PRIVILEGES ON `{pattern}`.* TO '{name}'@'%';
        """)

    async def remove(self, name: str) -> None:
        await self._sql(f"DROP DATABASE IF EXISTS {name}; DROP USER IF EXISTS '{name}'@'%';")

    async def usage(self, name: str) -> dict[str, Any]:
        output = await self._sql(f"""
            SET SESSION information_schema_stats_expiry = 0;
            SELECT IFNULL(SUM(data_length + index_length), 0) FROM information_schema.tables
                WHERE table_schema = '{name}';
            SELECT COUNT(*) FROM information_schema.processlist WHERE user = '{name}';
        """)  # noqa: S608  # `name` is ours
        size, connections = output.split()
        return {"bytes": int(size), "connections": int(connections)}

    async def ping(self) -> None:
        await self._sql("SELECT 1")

    def variables(self, variable: str, scheme: str, name: str, password: str) -> dict[str, str]:
        return {variable: f"{scheme}://{name}:{password}@{self.host}:3306/{name}"}

    async def dump(self, name: str, target: Path) -> None:
        with target.open("wb") as file:
            await self._shell(f"mysqldump -uroot {_MYSQL_DUMP} --events {name} | gzip", stdout=file)
        with target.open("rb") as file:
            await self._shell("gzip -dc | tail -n 1 | grep -q '^-- Dump completed'", stdin=file)

    async def restore(self, name: str, source: Path, old: Path) -> None:
        await self._replace(name, source, old, _MYSQL_LOAD)

    async def fetch(self, url: str, target: Path) -> None:
        parts = urlsplit(url)
        env = {
            "HOST": parts.hostname or "",
            "PORT": str(parts.port or 3306),
            "LOGIN": unquote(parts.username or "root"),
            "MYSQL_PWD": unquote(parts.password or ""),
            "NAME": unquote(parts.path.strip("/")),
        }
        script = f"""
            mysqldump -h "$HOST" -P "$PORT" -u "$LOGIN" {_MYSQL_DUMP} --column-statistics=0 "$NAME" \\
                > /tmp/dump || exit
            sed -E '{_MYSQL_CLEAN}' /tmp/dump | gzip
        """
        await _outside("mysql:8.4", script, env, target)

    async def load(self, name: str, password: str, source: Path, old: Path) -> None:
        client = f"env -u MYSQL_ROOT_PASSWORD MYSQL_PWD='{password}' mysql --binary-mode -u{name}"
        await self._replace(name, source, old, client)

    async def _fill(self, database: str, source: Path, client: str) -> None:
        await self._sql(f"DROP DATABASE IF EXISTS {database}; CREATE DATABASE {database};")
        with source.open("rb") as file:
            await self._shell(f"gzip -dc | {client} {database}", stdin=file)

    async def _replace(self, name: str, source: Path, old: Path, client: str) -> None:
        # A MySQL database cannot be renamed. So load it twice: first to prove that it works.
        trial = f"{name}_new"
        await self._sql(f"GRANT ALL PRIVILEGES ON {trial}.* TO '{name}'@'%';")
        try:
            await self._fill(trial, source, client)
        finally:
            await self._sql(
                f"DROP DATABASE IF EXISTS {trial}; REVOKE ALL PRIVILEGES ON {trial}.* FROM '{name}'@'%';"
            )
        await _swap(
            old,
            partial(self.dump, name),
            lambda: self._fill(name, source, client),
            lambda file: self._fill(name, file, _MYSQL_LOAD),
        )


class MongoDB(IDatabase):
    """Its administrator is used inside the container only, so no driver is needed."""

    host, variable = "mongodb", "MONGODB_URL"
    schemes: tuple[str, ...] = ("mongodb",)

    def __init__(self, container: str) -> None:
        self.container = container

    async def _shell(self, script: str, **options: Any) -> bytes:
        return await run(
            *("docker", "exec", "-i", self.container, "bash", "-c", f"set -eo pipefail; {script}"), **options
        )

    async def _js(self, script: str) -> bytes:
        login = "db.getSiblingDB('admin').auth('root', process.env.MONGO_INITDB_ROOT_PASSWORD);"
        return await self._shell("mongosh --quiet --file /dev/stdin", stdin=f"{login}\n{script}".encode())

    async def _tool(self, command: str, **options: Any) -> bytes:
        # As a file, because arguments are visible to every process.
        login = """--config <(printf 'password: "%s"' "$MONGO_INITDB_ROOT_PASSWORD") -u root"""
        return await self._shell(
            command.replace("LOGIN", f"{login} --authenticationDatabase admin --quiet"), **options
        )

    async def provision(self, name: str, password: str) -> None:
        # Both are free of quotes, see Postgres.
        await self._js(f"""
            const own = db.getSiblingDB('{name}');
            const account = {{pwd: '{password}', roles: ['readWrite', 'dbAdmin']}};
            own.getUser('{name}') ? own.updateUser('{name}', account)
                : own.createUser({{user: '{name}', ...account}});
        """)

    async def remove(self, name: str) -> None:
        await self._js(f"""
            const own = db.getSiblingDB('{name}');
            if (own.getUser('{name}')) own.dropUser('{name}');
            own.dropDatabase();
        """)

    async def usage(self, name: str) -> dict[str, Any]:
        output = await self._js(f"""
            const used = db.getSiblingDB('{name}').stats();
            const clients = db.getSiblingDB('admin').aggregate([
                {{$currentOp: {{allUsers: true, idleConnections: true}}}},
                {{$match: {{'effectiveUsers.user': '{name}'}}}},
            ]).toArray();
            print(used.dataSize + used.indexSize, clients.length);
        """)
        size, connections = output.split()
        return {"bytes": int(size), "connections": int(connections)}

    async def ping(self) -> None:
        # Its shell takes most of a second of CPU time to start: too much for something done so often.
        await self._shell("exec 3<>/dev/tcp/127.0.0.1/27017")

    def variables(self, variable: str, scheme: str, name: str, password: str) -> dict[str, str]:
        return {variable: f"{scheme}://{name}:{password}@{self.host}:27017/{name}"}

    async def dump(self, name: str, target: Path) -> None:
        with target.open("wb") as file:
            await self._tool(f"mongodump LOGIN --db {name} --archive | gzip", stdout=file)
        with target.open("rb") as file:
            await self._shell("gzip -t", stdin=file)

    async def _fill(self, database: str, source: Path) -> None:
        await self._js(f"db.getSiblingDB('{database}').dropDatabase()")
        with source.open("rb") as file:
            await self._tool(
                "gzip -dc | mongorestore LOGIN --archive --stopOnError "
                f"--nsFrom '$any$.$collection$' --nsTo '{database}.$collection$'",
                stdin=file,
            )

    async def restore(self, name: str, source: Path, old: Path) -> None:
        # A database cannot be renamed. So load it twice: first to prove that it works.
        trial = f"{name}_new"
        try:
            await self._fill(trial, source)
        finally:
            await self._js(f"db.getSiblingDB('{trial}').dropDatabase()")
        await _swap(
            old, partial(self.dump, name), lambda: self._fill(name, source), partial(self._fill, name)
        )

    async def fetch(self, url: str, target: Path) -> None:
        script = 'mongodump --quiet --uri "$SOURCE" --archive=/tmp/dump && gzip -c /tmp/dump'
        await _outside("mongo:8", script, {"SOURCE": url}, target)

    async def load(self, name: str, password: str, source: Path, old: Path) -> None:
        await self.restore(name, source, old)  # its dumps hold documents, not commands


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
def get_databases() -> Databases:
    config = get_config()
    return {
        ResourceKind.POSTGRES: Postgres(config.postgres_admin_url.get_secret_value()),
        ResourceKind.MYSQL: MySQL(config.mysql_container),
        ResourceKind.MONGODB: MongoDB(config.mongodb_container),
    }


@lru_cache
def get_providers() -> Providers:
    config = get_config()
    return {
        **get_databases(),
        ResourceKind.REDIS: RedisProvider(config.redis_admin_url.get_secret_value()),
        ResourceKind.RABBITMQ: RabbitMQ(config.rabbitmq_admin_url.get_secret_value()),
    }
