---
name: clean-backend
description: Write and structure NEW backend code in THIS repo's clean-architecture + CQRS FastAPI service under src/ — the domain-first layout (src/shared kernel + one package per module such as src/users, each with domain/application/infrastructure/presentation), command/query handlers, entities, value objects, I-prefixed port Protocols, SQLAlchemy repositories + per-module Unit of Work, config-injected infra services, the two exception hierarchies with per-module error codes, and thin endpoints with schema DTO convertors. Use whenever the user asks to add/write/refactor a handler, use case, endpoint, entity, value object, repository, port/interface, config-driven service, or a whole new module/aggregate here — "add an endpoint", "write a command/query handler", "create a new module/aggregate", "add a repository/service", "wire a celery task", "refactor this handler", "where does X go". For TESTING existing code use the cqrs-fastapi-pytest skill instead; this skill is for authoring the production code (and says to test every handler method).
---

# Writing backend code in this repo

Author code a reviewer here would approve on the first pass: correctly layered,
port-driven, thin at the edges, fat only in the domain. This skill encodes **this
repository's actual conventions** — where it and the live code disagree, the live
code wins, so read the nearest sibling before you write.

The repo ships exactly **one worked example module: `users`** (register, login,
refresh, logout, "get current user", update profile, change password,
request/confirm email verification, request/confirm password reset), plus a tiny
`health` module (readiness probe) and the `shared` kernel. `users` is the
reference for every pattern below — trace it end to end before adding a second
module. This skill generalizes that module into the recipe for any new one.

**This skill is for writing production code.** For tests, use
`cqrs-fastapi-pytest`. A handler is not done until every one of its methods is
covered by a test — see [Rule 12](#rule-12) and the testing skill.

## Step 0 — Read before you write

Never author from a file name or a generic CQRS template (a template gets half
of this backwards). Before adding anything:

1. Read the nearest existing sibling of the same kind — for now that is almost
   always the `users` counterpart: the closest handler
   (`src/users/application/handlers/<use_case>.py`), the user
   entity/repository/endpoints. Copy its shape.
2. Trace one full slice: request schema (`users/presentation/schemas.py`)
   → command DTO (`users/application/commands.py`) → handler
   (`users/application/handlers/register.py`) → entity method
   (`users/domain/entities.py`) → repository Protocol
   (`users/domain/repository.py`) → UoW port (`users/application/ports/uow.py`)
   → SQLAlchemy repository (`users/infrastructure/repository.py`) + UoW
   (`users/infrastructure/uow.py`) → provider (`users/presentation/providers.py`)
   → response schema.
3. Locate the ports you'll depend on (`<module>/domain/repository.py`,
   `<module>/application/ports/`, `shared/application/ports/`) and the exception
   modules (`shared/domain/exceptions.py`, `shared/application/exceptions.py`,
   `<module>/application/exceptions.py`). Depend on the Protocol, never the impl.

## The layout — where every kind of thing goes

The package root is `src/` (`pythonpath = ["src"]` in `pyproject.toml`), so
imports are `from users.domain.entities import User`,
`from shared.application.handlers import CommandHandler` — there is **no `src.`
or `app.` prefix**. Code is grouped **by module first, then by layer**.

```
src/
  main.py                        # composition root: create_app(api_routers, root_routers, error_statuses)
  worker.py                      # Celery app (composition root for tasks; include=[] for task modules)
  migrations/                    # Alembic; env.py imports every module's infrastructure/orm.py
  shared/                        # the kernel — imports NO module
    domain/                      # entities.py (Entity, IDEntity), value_objects.py (ValueObject,
                                 #   DefaultVO, IntVO, UuidVO), exceptions.py (DomainError + codes),
                                 #   repository.py (IRepository), pagination.py, clock.py, storage.py
    application/                 # commands.py / queries.py (marker bases), handlers.py
                                 #   (CommandHandler/QueryHandler), exceptions.py (ApplicationError + codes),
                                 #   ports/{uow,cache,storage,email}.py
    infrastructure/              # config.py, container.py, db/{conn,orm,repository,uow}.py,
                                 #   cache.py, storage.py, email.py, serializers.py,
                                 #   observability/, celery/{runtime,di}.py
    presentation/http/           # app.py (create_app), exceptions.py (shared status map + boot guard),
                                 #   wiring.py (shared deps), lifespan.py, middleware.py, schemas.py
  users/                         # the worked example module
    domain/                      # entities.py, value_objects.py, ids.py, enums.py, tokens.py,
                                 #   repository.py (IUserRepository), cache_keys.py
    application/                 # commands.py, queries.py, exceptions.py (UserErrorCode + leaves),
                                 #   ports/{uow,hasher,tokens,token_denylist}.py,
                                 #   handlers/<one file per use case>.py
    infrastructure/              # orm.py (UserORM), repository.py (SAUserRepository),
                                 #   uow.py (SAUserUnitOfWork), hasher.py, jwt_tokens.py, token_denylist.py
    presentation/                # endpoints.py (router), schemas.py, providers.py (adapter + handler deps),
                                 #   security.py (auth deps), errors.py (ERROR_STATUS)
  health/                        # application/{queries,handlers,ports}.py, infrastructure/probe.py,
                                 #   presentation/{endpoints,schemas,providers}.py
```

Small modules use flat files (`health/application/handlers.py`); `users` splits
`handlers/` and `ports/` into packages because it has many. Either is fine —
match the module you are in.

**The dependency rule, inside every module:**
**`domain` ← `application` ← `infrastructure` ← `presentation`.** Domain imports
nothing outward. Application imports only domain (its own and `shared`'s).
Infrastructure implements the ports; presentation wires impls to ports and calls
handlers. If you're importing `sqlalchemy`, `fastapi`, `jwt`, `passlib`, `redis`,
or `celery` under any `domain/` or `application/` package, you're in the wrong
layer.

**Module rules:** a module may import `shared.*`, another module's `domain` and
`application` ports, and `users.presentation.security` (the auth deps) — **never
another module's `infrastructure`**. `shared` imports no module. Both are
enforced by import-linter: run `PYTHONPATH=src uv run lint-imports` from
`backend/` (contracts under `[tool.importlinter]` in `pyproject.toml`).

## The rules (your rules, made specific to this codebase)

### Rule 1 — Modules own their layers; one direction {#rule-1}
Every module has `domain/`, `application/`, `infrastructure/`, `presentation/`.
New code goes in the innermost layer of the owning module that can hold it: a
rule about one aggregate's state → an entity method; a rule spanning aggregates
or needing a port → a handler; anything touching a DB, network, framework, or
secret → `infrastructure`. Something every module needs and that knows no
module → `shared/` (and only then).

### Rule 2 — Handlers orchestrate, they don't implement {#rule-2}
The single entrypoint is **`async def handle(self, cmd|query)`** — same name on
both `CommandHandler` and `QueryHandler` (`shared/application/handlers.py`). It
reads as a flow of named steps; split real work into self-describing private
methods (`_get_user`, `_verify_user`, `_issue_tokens`) that the entrypoint
orchestrates. One handler per file in `users/application/handlers/`.

The **transaction boundary lives only in the entrypoint**: `async with self._uow:`
appears in `handle`. On a write path, `await self._uow.commit()` is the last
state-changing line inside that block on success (`register.py`,
`update_profile.py`, `change_password.py`, `confirm_email.py`,
`confirm_password_reset.py`) — the UoW rolls back on exception and never
auto-commits. Read/verify-only handlers still open `async with self._uow:` but
**do not commit** (`login.py`, `refresh.py`, `get_current_user.py`,
`request_email_verification.py`, `request_password_reset.py` — verify by reading;
a handler that only reads must not bump the commit count). A handler that needs
no DB doesn't take a UoW at all (`logout.py` works only through the token
denylist). Private helpers use `self._uow.<repo>`; they neither open the context
nor commit.

### Rule 3 — Shared handler logic → the right layer {#rule-3}
When two+ handlers share a specific, non-trivial chunk, extract it: a pure
calculation with no I/O to a module function in the owning module's domain
(e.g. `users/domain/cache_keys.py` is this shape — plain functions, no I/O);
a stateful capability behind a new port + infra impl. Don't copy-paste across
handlers; don't hoist trivial one-liners.

### Rule 4 — Every service and repository has an I-prefixed Protocol {#rule-4}
Define the port first, as a `typing.Protocol` named `I<Name>` with `...`-bodied
methods, and depend only on the `I<Name>` type. **Location follows the port's
owner:**
- **Repository ports → `<module>/domain/repository.py`**: subclass the generic
  `IRepository[Entity, ID]` from `shared/domain/repository.py`
  (`class IUserRepository(IRepository[User, UserID], Protocol)`), adding
  aggregate-specific finders (`get_by_email`).
- **The module's UoW port → `<module>/application/ports/uow.py`**: the shared
  `IUnitOfWork` (`shared/application/ports/uow.py`) has **no repositories** —
  only `commit/flush/rollback` + the async context. Each module extends it with
  its own repository properties:
  `class IUserUnitOfWork(IUnitOfWork, Protocol)` with `users: IUserRepository`.
  Handlers take the module's UoW port, never the bare `IUnitOfWork`.
- **Module service ports → `<module>/application/ports/`** (`IHasher`, `ITokens`,
  `IRefreshTokenDenylist`; `health/application/ports.py` has `IHealthProbe`).
- **Cross-module service ports → `shared/application/ports/`** (`ICacheClient`,
  `IStorage`, `IEmailSender`) — only when the capability knows nothing about any
  module.

Naming is **`I`-prefix, never `…Protocol` suffix**. When you add a repository,
add its property to the module's UoW port. See `references/domain.md`.

### Rule 5 — Impls in infrastructure; service-specific values come from config {#rule-5}
Implement each port in the owning module's `infrastructure/` (or
`shared/infrastructure/` for shared ports) — `SA<Name>Repository` for SQLAlchemy
repos (subclassing `BaseSARepository` from `shared/infrastructure/db/repository.py`),
a tech-named class for services (`JWTTokens`, `PasslibHasher`,
`RedisRefreshTokenDenylist`, `RedisCache`, `S3Storage`) that **explicitly
subclasses its `I<Name>`**. Service-specific settings (token lifetimes, secret
keys, bucket names, bcrypt rounds) are injected as a **narrow per-concern config
object or value** from `shared/infrastructure/config.py` (e.g.
`JWTTokens(config.jwt)` where `config.jwt: JWTConfig`;
`PasslibHasher(config.auth.bcrypt_rounds)`) — never the whole `Config`, never a
value threaded through a method argument. Read secrets at the edge via
`.get_secret_value()`.

**CPU-bound or blocking work goes through `asyncio.to_thread`.** `IHasher` is
async: `PasslibHasher.hash`/`verify` run bcrypt via `asyncio.to_thread`, which
uses the bounded default executor the container installs
(`ThreadPoolExecutor(max_workers=config.app.threadpool_size)` in
`shared/infrastructure/container.py`). Do the same for any blocking SDK call.
See `references/infrastructure.md`.

### Rule 6 — Background work: reuse handlers through the Celery runtime {#rule-6}
The Celery scaffolding exists (`src/worker.py`,
`shared/infrastructure/celery/runtime.py`, `shared/infrastructure/celery/di.py`)
but there are **no task modules or dispatcher ports yet** — you are adding the
first. The pattern: a Celery task body reuses the **same handlers** as HTTP.
`celery/di.py`'s `inject_fastapi` rewrites FastAPI `Depends` into `fast_depends`
so the module's `providers.py` `*Dep` aliases resolve off-request, and
`get_runtime().run(coro)` drives the async handler on the worker's loop (the
container is bound per worker process in `runtime.py`). For fire-and-forget work
triggered from a handler, define a one-method `I<Name>Dispatcher` Protocol in
`<module>/application/ports/`, depend on it, and call it **after** commit
(outside the uow block) so state is durable first; the infra impl in
`<module>/infrastructure/` **lazily imports** the celery task inside `dispatch`
(avoids import cycles) and converts value objects to primitives
(`str(user_id.value)`) before `.delay(...)`.
> Note: `worker.py`'s `include=[]` is empty — add your task modules there as you
> create them.

### Rule 7 — Application errors are ApplicationError; domain errors are DomainError {#rule-7}
Raise only these two hierarchies from application/domain code — never a bare
`ValueError`/`Exception` (value objects raise `ValueError`/`TypeError` inside
`validate()`, but `ValueObject.__post_init__` re-wraps them into
`ValidationError`). The bases and generic families live in `shared`
(`ApplicationError` → `NotFound`, `Forbidden`, `Conflict`, `Unauthorized`;
`DomainError` → `ValidationError`, `Conflict`, `UnprocessableEntity`). **Error
codes are per module**: each module declares its own `StrEnum`
(`UserErrorCode` in `users/application/exceptions.py`) and its leaves subclass a
shared family, setting only `code: StrEnum = <ModuleErrorCode>.<MEMBER>`
(base classes annotate `code: StrEnum`). Raise with an `extra` context dict and
optional `msg`: `raise UserAlreadyExists({"email": email.value}, msg="…")` (the
`msg` is stored under `extra["extra_msg"]`). **Then map the new code to an HTTP
status in the module's `presentation/errors.py` `ERROR_STATUS`** — and make sure
that map is passed to `create_app(error_statuses=[...])` in `main.py`.
`create_app` runs a boot guard over every imported `ApplicationError`/`DomainError`
subclass; an unmapped code stops the app from booting. Codes render by value, so
keep them unique across modules. See `references/domain.md`.

### Rule 8 — Domain files hold only what they name {#rule-8}
`repository.py` holds **only** repository `Protocol`s. `entities.py` holds only
entities, `value_objects.py` only VOs, `ids.py` only id VOs, `enums.py` only
enums. No handler logic in the domain; no DTO assembly in an entity; no SQL in
any `domain/` or `application/` package.

### Rule 9 — Minimal comments; self-describing names carry the meaning {#rule-9}
No "what" comments. Names do the explaining — private methods named like the step
they perform, Protocol methods named like intents. Keep a **terse "why" comment
only** where the reason isn't in the code (a security/timing decision, a race, a
non-obvious rule — see the timing notes in `login.py`). Entities, VOs, DTOs,
enums get **no inline comments**; at most a single one-line docstring when a type
genuinely needs a why (see `HashedPassword`). See the density in
`references/domain.md`.

### Rule 10 — Endpoints are three lines; schemas do the converting {#rule-10}
A route function does exactly: build the command/query from the request, call the
handler, convert the result to a response — nothing else (see
`users/presentation/endpoints.py`). Put the conversions on the schemas. The
direction decides instance-vs-classmethod: **converting the object you already
hold (a request schema → a command) is an instance method; *constructing* a new
object from another (a result DTO → a response schema) is a classmethod.**
- **request → command/query**: instance method `to_dto(self) -> XCommand` on the
  request `Schema` — wraps raw values in VOs (`Email(self.email)`).
- **result DTO → response**: `@classmethod from_dto(cls, dto) -> XResponse` on the
  response `Schema`.
- **entity → result DTO**: a `@classmethod from_entity(...)` on the result DTO
  (lives with the query/command in `<module>/application/`).

Caller identity comes from the auth deps (`UIDDep` in
`users/presentation/security.py`) and path params. Handlers are injected via the
module's `presentation/providers.py` `*Dep` aliases, which build on the adapter
aliases in the same file (`UOWDep`, `TokensDep`, …) and the shared ones in
`shared/presentation/http/wiring.py`. See `references/presentation.md`.

### Rule 11 — Entities and value objects are dataclasses with behavior, not bags {#rule-11}
Entities: `@dataclass(slots=True)` extending `IDEntity[<X>ID]`, constructed via a
`@classmethod create(...)` (mints the id, sets sane defaults), mutated only
through named methods that enforce invariants (`change_password`, `activate`,
`verify_email`). **Timestamps are not on the entity** — `created_at`/`updated_at`
live on `BaseORM` with server defaults, so `create()` does not stamp time and the
domain stays clock-free except where a value genuinely needs it. Value objects:
`@dataclass(slots=True, frozen=True)` extending `DefaultVO[T]` (or `ValueObject`),
implementing `validate()` (normalize via `object.__setattr__`, raise `ValueError`
with a context dict on failure); ids are one-liners
`class <X>ID(UuidVO): pass` in `<module>/domain/ids.py`. Commands, queries and
result DTOs are `@dataclass(slots=True, frozen=True)`. This repo has **no
`UNSET`/sentinel** convention — if you need partial updates, introduce one
deliberately and consistently. See `references/domain.md`.

### Rule 12 — A handler isn't done until every method is tested {#rule-12}
Each handler entrypoint and each private method it orchestrates needs coverage —
happy path plus every failure branch (not-found, invalid-credentials, forbidden,
domain-rule violation), asserting both the result and the write-side contract
(`uow.commits == 1` on a committing success, `== 0` on failure paths and on
read/verify-only handlers). Use fakes for owned ports. Follow the
`cqrs-fastapi-pytest` skill for the how.

## Adding a whole new module — the checklist

Author in dependency order (inside-out) so each layer compiles against the one
below. Full templates in the references; `users` is the worked example to copy.
Say the module is `orders`:

1. **Domain** — `src/orders/domain/`: `ids.py` (`class OrderID(UuidVO): pass`),
   `enums.py` (StrEnum), `value_objects.py`, `entities.py`
   (`Order(IDEntity[OrderID])` + `create` + mutators), `repository.py`
   (`IOrderRepository(IRepository[Order, OrderID], Protocol)` + finders). New
   `DomainError` leaves only if the aggregate has invariants of its own.
2. **Application** — `src/orders/application/`: `ports/uow.py`
   (`IOrderUnitOfWork(IUnitOfWork, Protocol)` with an `orders` property) + any
   service ports; `commands.py` / `queries.py` (frozen dataclasses +
   `ResultDTO.from_entity`); `exceptions.py` (`OrderErrorCode(StrEnum)` + leaves
   subclassing the shared families); `handlers/<use_case>.py` (one per file).
3. **Infrastructure** — `src/orders/infrastructure/`: `orm.py`
   (`OrderORM(BaseORM)`); `repository.py` (`SAOrderRepository` with
   `map_to_entity`/`map_to_model`/`update_model`); `uow.py`
   (`SAOrderUnitOfWork(SAUnitOfWork, IOrderUnitOfWork)` — reset the cached repo
   in `__aenter__`, lazily build it in the property, exactly like
   `SAUserUnitOfWork`); service impls + a config sub-object in
   `shared/infrastructure/config.py` if needed.
4. **Migrations** — add `import orders.infrastructure.orm  # noqa: F401` to
   `src/migrations/env.py`, then `make migrate-new m="create orders"` and review
   the generated revision.
5. **Presentation** — `src/orders/presentation/`: `schemas.py`
   (`to_dto`/`from_dto`), `providers.py` (adapter deps such as
   `get_uow → SAOrderUnitOfWork(container.session_maker)` + handler `*Dep`s),
   `endpoints.py` (`router = APIRouter(prefix="/orders", tags=["Orders"])`, thin
   routes), `errors.py` (`ERROR_STATUS: dict[StrEnum, int]` mapping every
   `OrderErrorCode`).
6. **Register in `src/main.py`** — add the router to `api_routers=[...]` (served
   under `/api/v1`; `root_routers` is for unprefixed routes like `/health`) and
   the error map to `error_statuses=[...]`.
7. **Boundaries** — add `"orders"` to `[tool.importlinter]` `root_packages` and to
   the layers contract's `containers` in `pyproject.toml`; if `orders` must not
   see `users` internals, add it to the "never import another module's
   infrastructure" contract's `source_modules` (and add `"orders.infrastructure"`
   to `forbidden_modules` for the other modules). Run
   `PYTHONPATH=src uv run lint-imports`.
8. **Tests** — mirror under `tests/orders/{domain,application,…}/` (every dir a
   package); fakes in `tests/fakes/`, builders in `tests/factories/`; cover every
   handler method (Rule 12).

## References

- `references/domain.md` — entities, value objects, ids, enums, domain DTOs,
  the two exception hierarchies + per-module codes, repository/UoW/service port
  Protocols, comment density.
- `references/handlers.md` — command/query handler anatomy: orchestration, the
  uow boundary + commit placement, private-method decomposition, background work.
- `references/infrastructure.md` — SQLAlchemy repositories (`BaseSARepository` +
  `SA*` + map/update), the per-module UoW, config-injected services,
  `asyncio.to_thread`, secrets, the container, the Celery runtime, migrations.
- `references/presentation.md` — thin endpoints, request/response schemas with
  `to_dto`/`from_dto`, `providers.py`/`wiring.py` DI, the auth dep chain,
  pagination, per-module error maps, `create_app` and `main.py`.
