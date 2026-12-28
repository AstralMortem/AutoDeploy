# Domain layer — entities, VOs, enums, DTOs, ports, exceptions

Every `<module>/domain/` package (and `shared/domain/`) is the innermost ring:
**no `fastapi`, `sqlalchemy`, `celery`, `jwt`, `passlib`, `redis`, or `pydantic`
imports**, no I/O. Each file holds only what it names (Rule 8). Grounded in
`src/shared/domain/` (the bases) and `src/users/domain/` (the worked example);
copy its shape for a new module.

## Value objects — frozen, self-validating

`shared/domain/value_objects.py` gives you `ValueObject` (validates in
`__post_init__`, re-wraps `ValueError`/`TypeError` as **`ValidationError`**),
`DefaultVO[T]` (adds a `.value` field + `__str__`), and two ready-made bases
`IntVO` and `UuidVO`:

```python
@dataclass(slots=True, frozen=True)
class ValueObject:
    def __post_init__(self):
        try:
            self.validate()
        except (TypeError, ValueError) as exc:
            raise ValidationError({**getattr(exc, "extra", {})})

    def validate(self):  # overridable; plain method, not abstract
        pass


@dataclass(slots=True, frozen=True)
class DefaultVO(ValueObject, Generic[_T]):
    value: _T

    def __str__(self) -> str:
        return str(self.value)


@dataclass(slots=True, frozen=True)
class UuidVO(DefaultVO[uuid.UUID]):
    value: uuid.UUID = field(default_factory=uuid.uuid4)
```

A concrete VO — normalize inside `validate()` via `object.__setattr__` (it's
frozen), then check and `raise ValueError({...})` with a context dict
(`users/domain/value_objects.py`):

```python
@dataclass(slots=True, frozen=True)
class Email(DefaultVO[str]):
    def validate(self):
        normalized = self.value.strip().lower()
        if not _EMAIL_RE.match(normalized):
            raise ValueError({"email": self.value})
        object.__setattr__(self, "value", normalized)


@dataclass(slots=True, frozen=True)
class HashedPassword(DefaultVO[str]):
    """Already-hashed password digest; never a plaintext secret."""

    def validate(self):
        if not self.value:
            raise ValueError({"password": "empty"})
```

Ids are one-liners in `<module>/domain/ids.py` on top of `UuidVO` / `IntVO` — no
bodies (`users/domain/ids.py`):

```python
@dataclass(slots=True, frozen=True)
class UserID(UuidVO):
    pass
```

`UuidVO.value` defaults to a fresh `uuid4()`, so `UserID()` mints a new id and
`UserID(existing_uuid)` wraps one. Access the raw value as `.value`. Richer VOs
can add derived `@property`s (see `MediaKey.path`/`filename`/`extension` in
`shared/domain/storage.py`).

## Entities — mutable dataclass, behavior not a bag

`shared/domain/entities.py`: `Entity(ABC)` is an empty marker;
`IDEntity(Entity, Generic[_ID])` adds `id` plus identity-based `__eq__`/`__hash__`.
Concrete entity: `@dataclass(slots=True)` (mutable, **not** frozen), extending
`IDEntity[<X>ID]`. `users/domain/entities.py`:

```python
@dataclass(slots=True)
class User(IDEntity[UserID]):
    first_name: str
    last_name: str
    email: Email
    password: HashedPassword
    role: UserRole
    is_active: bool
    is_email_verified: bool

    @classmethod
    def create(
        cls,
        *,
        first_name: str,
        last_name: str,
        email: Email,
        password: HashedPassword,
        role: UserRole = UserRole.USER,
        is_active: bool = True,
        is_email_verified: bool = False,
    ) -> User:
        return cls(
            id=UserID(),
            first_name=first_name,
            last_name=last_name,
            email=email,
            password=password,
            role=role,
            is_active=is_active,
            is_email_verified=is_email_verified,
        )

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def update_profile(
        self, *, first_name: str | None = None, last_name: str | None = None
    ) -> None:
        if first_name is not None:
            self.first_name = first_name
        if last_name is not None:
            self.last_name = last_name

    def change_password(self, password: HashedPassword) -> None:
        self.password = password

    def verify_email(self) -> None:
        self.is_email_verified = True

    def activate(self) -> None:
        self.is_active = True

    def deactivate(self) -> None:
        self.is_active = False
```

Conventions:
- **Construct only via `create()`** — it mints the id and sets sane defaults
  (role, flags). Never `User(...)` from application code.
- **Mutate only through named methods** that enforce the invariant. No setting
  fields from the handler.
- **No timestamps on the entity.** `created_at`/`updated_at` are columns on
  `BaseORM` (`shared/infrastructure/db/orm.py`) with `server_default=func.now()`
  (and `server_onupdate`), so the database owns them. `create()` does **not**
  call `clock.now()`, and the domain stays clock-free unless a value genuinely
  needs a timestamp (`shared/domain/clock.py` exposes `now()`/`default_tz()` for
  those cases).
- **No `UNSET`/sentinel exists in this repo.** If a new aggregate needs partial
  updates that distinguish "omit" from "set null", introduce a sentinel
  deliberately and use it consistently — don't overload `None`.
- Derived facts are `@property` (`full_name`).
- **Identity equality:** declare concrete entities with
  `@dataclass(slots=True, eq=False)`. Without `eq=False` the dataclass
  regenerates a field-based `__eq__` and sets `__hash__ = None`, silently
  overriding `IDEntity`'s id-based `__eq__`/`__hash__`. With it, two entities
  with the same id are equal and hash alike (`tests/users/domain/test_entities.py`).
- **No inline comments**; one-line docstring only where a type's *why* isn't
  obvious (as on `HashedPassword`).

## Enums

`StrEnum`s for a module live in `<module>/domain/enums.py` (`UserRole`,
`TokenType`). Nothing else in that file.

## Domain DTOs and helpers

Framework-free data carriers sit next to what they describe:
`users/domain/tokens.py` (`TokenPayload`), `shared/domain/pagination.py`
(`Page`/`PageParams`, with `InvalidPageParam` guards and `offset`/`limit`/`pages`
derivations), `shared/domain/storage.py` (`MediaKey`, `UploadFileForm`). Frozen
dataclasses, no I/O. Pure helper functions a module needs (no I/O) live in a
named domain file too — `users/domain/cache_keys.py` builds the Redis key strings
for the token denylist.

## Ports — Protocols, I-prefixed, nothing else in the file (Rules 4 & 8)

**Repository ports live in `<module>/domain/repository.py`**, on top of the
generic base in `shared/domain/repository.py`:

```python
# shared/domain/repository.py
class IRepository(Protocol[_T, _ID_contra]):
    async def get(self, id: _ID_contra) -> _T | None: ...
    async def add(self, entity: _T) -> None: ...
    async def update(self, entity: _T) -> _T: ...
    async def delete(self, entity: _T) -> None: ...


# users/domain/repository.py
class IUserRepository(IRepository[User, UserID], Protocol):
    async def get_by_email(self, email: Email) -> User | None: ...
```

**The Unit of Work port is split.** `shared/application/ports/uow.py` defines the
transaction only — **no repositories**:

```python
class IUnitOfWork(Protocol):
    async def __aenter__(self) -> Self: ...
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None: ...
    async def commit(self) -> None: ...
    async def flush(self) -> None: ...
    async def rollback(self) -> None: ...
```

Each module extends it with its repositories in
`<module>/application/ports/uow.py`, and its handlers depend on that:

```python
# users/application/ports/uow.py
class IUserUnitOfWork(IUnitOfWork, Protocol):
    @property
    def users(self) -> IUserRepository: ...
```

**Service ports live in the application ring**, never the domain:
- module-specific → `<module>/application/ports/` (`IHasher` in `hasher.py`,
  `ITokens` in `tokens.py`, `IRefreshTokenDenylist` in `token_denylist.py`;
  `health/application/ports.py` holds `IHealthProbe`);
- module-agnostic → `shared/application/ports/` (`ICacheClient`, `IStorage`,
  `IEmailSender`).

```python
# users/application/ports/tokens.py
class ITokens(Protocol):
    def create_access_token(self, user_id: UserID, role: UserRole) -> str: ...
    def create_refresh_token(self, user_id: UserID, role: UserRole) -> str: ...
    def create_email_token(self, user_id: UserID, role: UserRole) -> str: ...
    def create_password_reset_token(self, user_id: UserID, role: UserRole) -> str: ...
    def decode(self, token: str) -> TokenPayload: ...


# users/application/ports/hasher.py — async: the impl offloads bcrypt to a thread
class IHasher(Protocol):
    async def hash(self, plain: str) -> HashedPassword: ...

    async def verify(self, plain: str, hashed: HashedPassword | None) -> bool:
        """``hashed=None`` costs the same as a real check and returns False, so
        unknown accounts can't be told apart by response time."""
        ...
```

Naming is **`I`-prefix, never `…Protocol` suffix**. Methods have `...` bodies and
type domain types only (VOs, entities, `Page`, domain DTOs) — no ORM, no
SQLAlchemy. A port whose impl does CPU-bound or blocking work is declared
`async` so the impl can use `asyncio.to_thread` (see infrastructure.md). **When
you add a repository, add its property to the module's UoW port.**

## Exceptions — two parallel hierarchies, per-module codes (Rule 7)

The bases live in `shared`: `shared/domain/exceptions.py` (`DomainError` +
`DomainErrorCode`) and `shared/application/exceptions.py` (`ApplicationError` +
`ApplicationErrorCode`). Each carries a class-level `code` annotated as
**`StrEnum`** (so any module's enum fits) and a per-instance `extra` dict:

```python
class ApplicationError(Exception):
    code: StrEnum = ApplicationErrorCode.APPLICATION_ERROR
    extra: dict[str, Any] = {}  # noqa: RUF012

    def __init__(
        self, extra: dict[str, Any] | None = None, msg: str | None = None
    ) -> None:
        self.extra = dict(self.__class__.extra)  # copy — never mutate the shared default
        if extra is not None:
            self.extra.update(extra)
        if msg is not None:
            self.extra["extra_msg"] = msg  # msg lands under extra["extra_msg"]


class NotFound(ApplicationError):
    code: StrEnum = ApplicationErrorCode.NOT_FOUND
```

A module owns its codes and leaves (`users/application/exceptions.py`):

```python
class UserErrorCode(StrEnum):
    INVALID_TOKEN = auto()
    EXPIRED_TOKEN = auto()
    INVALID_CREDENTIALS = auto()
    USER_NOT_FOUND = auto()
    USER_ALREADY_EXISTS = auto()


class UserNotFound(NotFound):
    code: StrEnum = UserErrorCode.USER_NOT_FOUND
```

The current families:
- **Shared application** (`shared/application/exceptions.py`): `NotFound`,
  `Forbidden`, `Conflict`, `Unauthorized`.
- **Shared domain** (`shared/domain/exceptions.py`): `ValidationError`,
  `InvalidPageParam` (`< ValidationError`), `Conflict`, `UnprocessableEntity`.
- **users** (`users/application/exceptions.py`): `InvalidToken`
  (`< Unauthorized`), `ExpiredToken` (`< InvalidToken`), `InvalidCredentials`
  (`< Unauthorized`), `UserNotFound` (`< NotFound`), `UserAlreadyExists`
  (`< Conflict`).

To add an error:
1. Add a member to the **module's** code `StrEnum` (`ORDER_NOT_FOUND = auto()` in
   `OrderErrorCode`). Codes render by value, so keep them unique across modules.
2. Subclass the right shared family and set only `code: StrEnum = …`. One-line
   docstring if the *why* is subtle.
3. Raise with context: `raise UserAlreadyExists({"email": email.value}, msg="…")`.
4. **Map the code in the module's `presentation/errors.py` `ERROR_STATUS`** and
   make sure that map is in `create_app(error_statuses=[...])` in `main.py` —
   an unmapped code trips the boot guard (see presentation.md).

Application vs domain: raise a **domain** error for a broken value/aggregate
invariant (`ValidationError` from a VO, `UnprocessableEntity`); an **application**
error for a use-case/authorization/lookup outcome (`UserNotFound`, `Forbidden`,
`InvalidCredentials`). Never raise a bare `Exception`/`ValueError` from a handler
or entity method — a VO's internal `ValueError` is fine because the base re-wraps
it into `ValidationError`.

## Command / query / result DTOs

Frozen dataclasses in `<module>/application/commands.py` and
`<module>/application/queries.py`, subclassing the empty marker bases from
`shared/application/commands.py` (`Command`, `CommandResultDTO`) and
`shared/application/queries.py` (`Query`, `QueryResultDTO`). Result DTOs own the
`from_entity` convertor:

```python
@dataclass(slots=True, frozen=True)
class RegisterCommand(Command):
    email: Email
    password: str
    first_name: str
    last_name: str

@dataclass(slots=True, frozen=True)
class AuthTokensResultDTO(CommandResultDTO):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

@dataclass(slots=True, frozen=True)
class UserResultDTO(QueryResultDTO):
    id: UserID
    email: str
    ...
    @classmethod
    def from_entity(cls, user: User) -> UserResultDTO:
        return cls(id=user.id, email=user.email.value, ...)
```

Commands carry **VOs** where the domain uses them (`Email`, `UserID`); result
DTOs may carry VOs or primitives — the schema layer bridges raw ↔ VO at the edge
(see presentation.md).
