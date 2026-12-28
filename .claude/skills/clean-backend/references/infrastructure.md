# Infrastructure layer — repositories, UoW, services, config, container, celery

Each `<module>/infrastructure/` implements that module's ports; shared adapters
(DB plumbing, cache, storage, email, config, container, observability, Celery
runtime) live in `shared/infrastructure/`. Infrastructure imports `domain` and
`application` (to satisfy the Protocols and use domain types), but they never
import it. Another module never imports your `infrastructure` (import-linter
enforces this). Grounded in `src/users/infrastructure/` and
`src/shared/infrastructure/`.

## SQLAlchemy repositories — `SA<Name>Repository`

Subclass the shared base `BaseSARepository[Entity, ORM, ID]`
(`shared/infrastructure/db/repository.py`) **and** declare the domain Protocol;
implement the three mapping hooks. `users/infrastructure/repository.py`:

```python
class SAUserRepository(BaseSARepository[User, UserORM, UserID], IUserRepository):
    orm_model = UserORM

    def map_to_entity(self, model: UserORM) -> User:        # ORM row -> domain entity
        return User(id=UserID(model.id), first_name=model.first_name,
                    email=Email(model.email), password=HashedPassword(model.password),
                    role=UserRole(model.role), is_active=model.is_active, ...)

    def map_to_model(self, entity: User) -> UserORM:        # domain -> new ORM row
        return UserORM(id=entity.id.value, first_name=entity.first_name,
                       email=entity.email.value, password=entity.password.value,
                       role=entity.role.value, is_active=entity.is_active, ...)

    def update_model(self, model: UserORM, entity: User) -> None:   # in-place field copy
        model.first_name = entity.first_name
        model.email = entity.email.value
        ...

    async def get_by_email(self, email: Email) -> User | None:      # custom finder
        stmt = select(UserORM).where(UserORM.email == email.value).limit(1)
        result = await self._session.scalars(stmt)
        model = result.first()
        return self.map_to_entity(model) if model is not None else None
```

A custom **paginated** finder builds the `Select`, orders it, and hands it to the
base `paginate(stmt, params)` — the order-by must end with a stable tiebreaker so
pages don't skip or duplicate rows:

```python
    async def list_active(self, params: PageParams) -> Page[User]:
        stmt = self.select_stmt.where(UserORM.is_active.is_(True))
        # `id` is the stable tiebreaker so rows sharing an `updated_at` keep a
        # deterministic order across pages (no skips/dupes under limit/offset).
        stmt = stmt.order_by(UserORM.updated_at.desc(), UserORM.id)
        return await self.paginate(stmt, params)
```

Conventions:
- `get`, `add`, `update`, `delete`, `paginate`, and single-column identity
  handling come from `BaseSARepository`. You implement `map_to_entity` /
  `map_to_model` / `update_model` (the base raises `NotImplementedError` for
  them) and any custom finder.
- **Boundary conversion is total**: entities in/out, `.value` on VOs when hitting
  ORM columns, wrap columns back into VOs when building the entity. No VO leaks
  into a query column; no ORM object leaks out of the repo.
- ORM models (`<Name>ORM`) live in `<module>/infrastructure/orm.py` and extend
  `BaseORM` (`shared/infrastructure/db/orm.py`), which supplies
  `created_at`/`updated_at` server defaults and a `type_annotation_map`/naming
  convention. Repos never return ORM objects.
- `paginate(stmt, params)` runs a count + a limit/offset window and returns a
  domain `Page[Entity]`.

## Unit of Work — shared base, one subclass per module

`SAUnitOfWork(factory)` in `shared/infrastructure/db/uow.py` implements the shared
`IUnitOfWork`: an async context manager that opens a session from the
`async_sessionmaker` on `__aenter__`, rolls back on `__aexit__` exception (and
always closes), and exposes `commit/flush/rollback`. On an `IntegrityError`
`commit`/`flush` roll back and raise `Conflict` (409) — a constraint violation
never looks like success. **It has no repositories.**

Each module subclasses it and implements its own UoW port, building each
repository lazily per transaction. `users/infrastructure/uow.py`:

```python
class SAUserUnitOfWork(SAUnitOfWork, IUserUnitOfWork):
    _users: IUserRepository | None = None

    async def __aenter__(self) -> Self:
        self._users = None  # a fresh repo per session
        return await super().__aenter__()

    @property
    def users(self) -> IUserRepository:
        if self._users is None:
            self._users = SAUserRepository(self.session)
        return self._users
```

**When you add a repository, add its property both to the module's UoW port
(`<module>/application/ports/uow.py`) and to this subclass.**

## Services — config-injected, subclass the port (Rule 5)

An impl explicitly subclasses its `I<Name>` (documents intent even though
Protocols are structural) and takes a **narrow per-concern config object**, not
the whole `Config`. `users/infrastructure/jwt_tokens.py`:

```python
class JWTTokens(ITokens):
    def __init__(self, config: JWTConfig):  # just the JWT slice
        self._config = config

    def create_access_token(self, user_id: UserID, role: UserRole) -> str:
        return self._encode(
            user_id, role, TokenType.ACCESS, self._config.access_token_lifetime
        )

    def _encode(self, user_id, role, token_type, lifetime) -> str:
        issued_at = clock.now()
        claims = {
            "sub": str(user_id.value),
            "role": role.value,
            "type": token_type.value,
            "iat": issued_at,
            "exp": issued_at + timedelta(seconds=lifetime),
        }
        return jwt.encode(
            claims,
            self._config.secret_key.get_secret_value(),  # secret read at the edge
            algorithm=self._config.algorithm,
        )
```

Other impls follow the same shape: `PasslibHasher(IHasher)`
(`users/infrastructure/hasher.py`, takes `rounds` from `config.auth.bcrypt_rounds`),
`RedisRefreshTokenDenylist(IRefreshTokenDenylist)`
(`users/infrastructure/token_denylist.py`, takes the redis client),
`RedisCache(ICacheClient)` (`shared/infrastructure/cache.py`),
`S3Storage(IStorage)` (`shared/infrastructure/storage.py`, takes the container's
`s3_client` + `StorageConfig`), `ConsoleEmailSender(IEmailSender)`
(`shared/infrastructure/email.py`). Inject a per-concern config object **when the
service has tunable settings** (`JWTTokens(config.jwt)`,
`S3Storage(client, config.storage)`); a service with none takes only what it
needs — `RedisCache(client)` takes just the client. The rule is "no whole
`Config`, no values threaded through method args," not "every service takes a
config."

- Lifetimes/secrets/bucket names come from config — **never** hard-coded, never
  passed from the domain, never threaded as a method argument.
- Read secrets via `.get_secret_value()` only inside infra.

### CPU-bound and blocking work → `asyncio.to_thread`

The event loop must never run bcrypt, a sync SDK, or file I/O inline. Offload it
with `asyncio.to_thread`, which runs on the loop's default executor — the
container replaces it with a **bounded** `ThreadPoolExecutor`
(`max_workers=config.app.threadpool_size`, env `APP__THREADPOOL_SIZE`) in
`create_container()`. `users/infrastructure/hasher.py`:

```python
class PasslibHasher(IHasher):
    """bcrypt is CPU-bound (~250 ms at 12 rounds): every call runs on the default
    executor so it never blocks the event loop. Build once per process."""

    async def hash(self, plain: str) -> HashedPassword:
        return HashedPassword(await asyncio.to_thread(self._context.hash, plain))

    async def verify(self, plain: str, hashed: HashedPassword | None) -> bool:
        if hashed is None:  # burn a dummy check: unknown users cost the same
            await asyncio.to_thread(self._context.verify, plain, self._dummy_hash)
            return False
        return await asyncio.to_thread(self._context.verify, plain, hashed.value)
```

The port is declared `async` precisely so the impl can do this. An expensive
stateless impl is built once per process (`providers.py` caches `PasslibHasher`
per rounds value with `functools.cache`).

### Config shape — `shared/infrastructure/config.py`

pydantic-settings: one `BaseSettings` sub-config **per concern** (`AppConfig`,
`DBConfig`, `CacheConfig`, `HTTPClientConfig`, `AuthConfig`, `CeleryConfig`,
`StorageConfig`, `JWTConfig`, `CORSConfig`, `ObservabilityConfig`), nested under
a root `Config` with `env_nested_delimiter="__"` and an `alias` per group (e.g.
`jwt: JWTConfig = Field(alias="JWT")`). So env names are nested with `__`:
`JWT__SECRET_KEY`, `DATABASE__URL`, `AUTH__BCRYPT_ROUNDS`,
`OBSERVABILITY__OTLP_ENDPOINT`. Access via `@lru_cache def get_config()`. A
service receives `config.jwt`, not `config`. A new sub-config also needs its keys
in `env.example` (`scripts/check_env_example.py` checks this).

## The container — process-wide singletons

`shared/infrastructure/container.py` holds the long-lived clients (SQLAlchemy
`engine` + `session_maker`, `redis_client`, `httpx_client`, `s3_client`, the
bounded `executor`) in a `Container` dataclass. `create_container()` builds them
inside an `AsyncExitStack` (and installs the executor as the loop's default); the
FastAPI lifespan (`shared/presentation/http/lifespan.py`) and the Celery runtime
bind it via `set_container()` / `get_container()`. Adapter providers in each
module's `presentation/providers.py` (and the shared ones in
`shared/presentation/http/wiring.py`) pull dependencies off the container. This
is also where runtime instrumentation is attached (`instrument_sqlalchemy`,
`instrument_runtime`).

## Migrations

Alembic lives in `src/migrations/`. `env.py` targets `BaseORM.metadata` and
**imports every module's `orm.py`** (`import users.infrastructure.orm  # noqa: F401`)
so autogenerate sees all tables. A new module adds its import there, then
`make migrate-new m="…"` and review the revision in `migrations/versions/`.

## Celery (Rule 6)

The scaffolding exists but there are **no dispatcher ports or task modules yet** —
you're adding the first:
- `src/worker.py` builds the `Celery` app and wires
  `setup_worker_observability`, plus `worker_process_init`/`shutdown` signals that
  start/stop the per-process runtime. Its `include=[]` is empty — add your task
  modules there as you create them (e.g. `"orders.infrastructure.tasks"`).
- `shared/infrastructure/celery/runtime.py` (`CeleryRuntime`) owns a dedicated
  event loop and the process-wide container (`create_container(for_worker=True)`,
  smaller DB pool); `get_runtime().run(coro)` drives an async handler on the
  worker loop.
- `shared/infrastructure/celery/di.py` (`inject_fastapi`) rewrites FastAPI
  `Depends` into `fast_depends` so the module's `providers.py` `*Dep` aliases
  resolve **off-request** inside a task.

The pattern for fire-and-forget work: define a one-method `I<Name>Dispatcher`
Protocol in `<module>/application/ports/`; the handler depends on it and calls
`.dispatch(...)` **after** commit (outside the uow block). The infra impl in
`<module>/infrastructure/` **lazily imports** the celery task inside `dispatch`
(breaks the handler↔task import cycle) and converts VOs to primitives
(`str(user_id.value)`) before `.delay(...)`. The task body reuses the same handler
via `inject_fastapi` + `get_runtime().run(...)`.

## Checklist for a new infra piece

- [ ] Repo: `SA<Name>Repository(BaseSARepository[<Ent>, <Ent>ORM, <Ent>ID], I<Name>Repository)`
      in `<module>/infrastructure/repository.py` with
      `map_to_entity`/`map_to_model`/`update_model`; VOs ↔ columns at the boundary.
- [ ] Registered as a lazy property on the module's `SA<Module>UnitOfWork` (reset in
      `__aenter__`) and on its `I<Module>UnitOfWork` port.
- [ ] ORM model in `<module>/infrastructure/orm.py` extends `BaseORM`; imported in
      `migrations/env.py`; alembic revision created.
- [ ] Service subclasses its `I<Name>`, takes a per-concern config object, reads
      secrets via `.get_secret_value()`; blocking/CPU-bound calls via
      `asyncio.to_thread`.
- [ ] Config values in a sub-`BaseSettings`, not literals/args; `env.example` updated.
- [ ] Adapter provider added to `<module>/presentation/providers.py` (or
      `shared/presentation/http/wiring.py` if shared).
- [ ] Dispatcher (if async): port in `<module>/application/ports/`; impl lazy-imports
      the task, converts VOs to primitives, dispatched after commit with
      compensation; task module listed in `worker.py`'s `include`.
