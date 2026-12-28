# Handlers — command & query

Handlers are the application ring. They orchestrate; they do not implement I/O
themselves (that's ports) and they do not hold business invariants (those are
entities). Grounded in `src/users/application/handlers/` (one file per use case)
and `src/health/application/handlers.py`. The `users` handlers are the worked
examples.

## The base classes

`shared/application/handlers.py` — **both** define the entrypoint as `handle`:

```python
class CommandHandler(ABC, Generic[_C, _CR]):
    @abstractmethod
    async def handle(self, cmd: _C) -> _CR:
        raise NotImplementedError


class QueryHandler(ABC, Generic[_Q, _QR]):
    @abstractmethod
    async def handle(self, query: _Q) -> _QR:
        raise NotImplementedError
```

Extend the right one; the method is `handle` in both.

## Anatomy — constructor takes ports, entrypoint owns the transaction

`users/application/handlers/register.py` (the canonical write shape):

```python
class RegisterCommandHandler(CommandHandler[RegisterCommand, AuthTokensResultDTO]):
    def __init__(self, uow: IUserUnitOfWork, hasher: IHasher, tokens: ITokens):
        self._uow = uow  # ports only, typed as Protocols; single underscore
        self._hasher = hasher
        self._tokens = tokens

    async def handle(self, cmd: RegisterCommand) -> AuthTokensResultDTO:
        async with self._uow:  # transaction boundary — ONLY here
            await self._check_user_not_exist(cmd.email)
            user = await self._create_user(cmd)
            await self._uow.commit()  # explicit, inside the block
            return self._issue_tokens(user)

    async def _check_user_not_exist(self, email: Email):
        if await self._uow.users.get_by_email(email) is not None:
            raise UserAlreadyExists({"email": email.value})

    async def _create_user(self, cmd: RegisterCommand) -> User:
        user = User.create(
            first_name=cmd.first_name,
            last_name=cmd.last_name,
            email=cmd.email,
            password=await self._hasher.hash(cmd.password),  # IHasher is async
        )
        await self._uow.users.add(user)
        return user

    def _issue_tokens(self, user: User) -> AuthTokensResultDTO:
        return AuthTokensResultDTO(
            access_token=self._tokens.create_access_token(user.id, user.role),
            refresh_token=self._tokens.create_refresh_token(user.id, user.role),
        )
```

Rules this demonstrates:
- **Constructor injection, typed to Protocols.** The UoW is the module's port
  (`IUserUnitOfWork`), never the bare shared `IUnitOfWork` — the bare one has no
  repositories. No service locator, no globals. Stored as `self._<name>`.
- **`async with self._uow:` only in the entrypoint.** Repositories are reached via
  `self._uow.<repo>` (`.users`). `SAUnitOfWork.__aexit__` rolls back on exception
  and never auto-commits — so a write path ends with an explicit
  `await self._uow.commit()` inside the block.
- **Guard → raise application error with a context dict.** `str(vo.value)` / `.value`
  for ids/emails in the dict.
- **Real work split into `_verb` private methods** the entrypoint orchestrates.
- **Await every port call that is async** — `hasher.hash`/`verify`, repository
  methods, denylist, email sender. `ITokens` is sync (cheap HMAC).

## Not every handler commits

A handler that only reads/verifies opens the context but **does not commit** — so
the commit count stays 0. `users/application/handlers/login.py` verifies
credentials and mints tokens without a write:

```python
async def handle(self, cmd: LoginCommand) -> AuthTokensResultDTO:
    async with self._uow:
        user = await self._get_user(cmd.email, cmd.password)
        await self._verify_user(user, cmd.password)
        return self._issue_tokens(user)


async def _get_user(self, email: Email, password: str) -> User:
    user = await self._uow.users.get_by_email(email)
    if user is None:
        await self._hasher.verify(password, None)  # same cost as a real check
        raise InvalidCredentials()
    return user


async def _verify_user(self, user: User, password: str):
    # Always verify, so inactive accounts cost the same as active ones.
    valid = await self._hasher.verify(password, user.password)
    if not user.is_active or not valid:
        raise InvalidCredentials()
```

Unknown email, wrong password and inactive account all raise the **same**
`InvalidCredentials` and all pay for one bcrypt check — don't leak which one
failed, by message or by timing.

`users/application/handlers/refresh.py` does its token checks *before* opening
the UoW, then reads the user (still no commit):

```python
async def handle(self, cmd: RefreshTokensCommand) -> AuthTokensResultDTO:
    token = await self._verify_token(cmd.refresh_token)  # decode, REFRESH type, denylist
    async with self._uow:
        user = await self._get_user(token.user_id)  # raises InvalidToken if gone/inactive
        return self._issue_tokens(user)
```

And a handler that touches no table takes no UoW at all —
`users/application/handlers/logout.py` works only through `ITokens` and
`IRefreshTokenDenylist`.

Notes:
- Private helpers `_verb` **use `self._uow` / `self._<port>`** but never open the
  context or commit — the entrypoint owns that.
- The only comments present are **why** comments (timing/enumeration safety), not
  **what** — see Rule 9.
- Side effects that are not part of the transaction (sending an email) happen
  **after** the `async with` block — see `request_password_reset.py`.

## Query handlers — read side, no commit

`users/application/handlers/get_current_user.py`. The handler opens
`async with self._uow:`, reads, and builds the result DTO — it does **not**
commit:

```python
class GetCurrentUserQueryHandler(QueryHandler[GetCurrentUserQuery, UserResultDTO]):
    def __init__(self, uow: IUserUnitOfWork):
        self._uow = uow

    async def handle(self, query: GetCurrentUserQuery) -> UserResultDTO:
        async with self._uow:
            user = await self._get_user(query.user_id)
        return UserResultDTO.from_entity(user)  # DTO assembly can be after the block

    async def _get_user(self, uid: UserID) -> User:
        user = await self._uow.users.get(uid)
        if user is None:
            raise UserNotFound({"user_id": str(uid.value)})
        return user
```

- Method is `handle` (same as commands). Authorization about a *resource* (owner
  check, etc.) lives here, raising `Forbidden`.
- A list handler returns a domain `Page[DTO]`; the endpoint wraps it with
  `PageResponse.from_page(...)` (see presentation.md).
- A query that needs no DB takes only its port —
  `health/application/handlers.py`'s `CheckReadinessQueryHandler(probe: IHealthProbe)`.

## Shared logic — where it goes (Rule 3)

| Shared thing | Put it in |
|---|---|
| Pure calculation, no I/O (status derivation, pricing, key building) | a module function in `<module>/domain/<x>.py` (like `users/domain/cache_keys.py`) |
| Stateful capability (hashing, token codec, storage, external call) | a new port in `<module>/application/ports/` (or `shared/application/ports/` if module-agnostic) + an infra impl |
| Async fire-and-forget | a dispatcher port + a Celery task (see infrastructure.md, Rule 6) |

Don't extract trivial one-liners; don't leave a big specific block copy-pasted.

Reusable **read logic that loads-and-authorizes** (fetch a resource, raise
`NotFound`/`Forbidden`) that several handlers in the same module share can be
pulled into a module-level private helper function in
`<module>/application/handlers/` (e.g. a `_common.py`), so each handler just
calls it rather than re-copying the guard.

## Background work (Rule 6)

There are no dispatcher ports or Celery tasks yet — you'd be adding the first.
Trigger async work **after** the state is durably committed (i.e. after the
`async with self._uow:` block), via a dispatcher port defined in
`<module>/application/ports/`. If dispatch can fail after a commit, run a
compensating action. The task body reuses the same handlers off-request through
`shared/infrastructure/celery/di.py`'s `inject_fastapi` +
`get_runtime().run(...)`. See infrastructure.md.

## Checklist for a new handler

- [ ] One file in `<module>/application/handlers/`; extends `CommandHandler`/
      `QueryHandler` from `shared.application.handlers`; entrypoint is `handle`.
- [ ] Constructor takes ports typed as `I…` Protocols (the module's UoW port, not
      bare `IUnitOfWork`), stored as `self._x`.
- [ ] `async with self._uow:` only in the entrypoint; a **write** path ends with an
      explicit `commit()`; a read/verify-only path never commits.
- [ ] Real work split into `_verb` private methods that use `self._uow`.
- [ ] Every async port call awaited; no blocking/CPU-bound call inline (that
      belongs in an infra impl behind `asyncio.to_thread`).
- [ ] Guards raise `ApplicationError`/`DomainError` subclasses with a context dict.
- [ ] Result built via `ResultDTO.from_entity(...)`.
- [ ] Shared specific logic extracted per Rule 3, not duplicated.
- [ ] A handler `*Dep` added to `<module>/presentation/providers.py`.
- [ ] Every method covered by tests (Rule 12 / cqrs-fastapi-pytest).
