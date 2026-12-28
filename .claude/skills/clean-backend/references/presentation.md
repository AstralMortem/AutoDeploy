# Presentation layer — endpoints, schemas, DI, errors

Each `<module>/presentation/` is that module's FastAPI edge; the shared HTTP
plumbing (app factory, exception handlers, shared deps, middleware, base schemas)
lives in `shared/presentation/http/`. Presentation imports `application`
(commands, queries, handlers) and depends on ports through DI; it touches infra
impls **only** in `providers.py` (and `wiring.py`), where it builds them. Grounded
in `src/users/presentation/` (the worked example) and
`src/shared/presentation/http/`.

## Endpoints are three lines (Rule 10)

`users/presentation/endpoints.py`:

```python
router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/register",
    response_model=schemas.TokensResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    body: schemas.RegisterRequest, handler: providers.RegisterCommandHandlerDep
):
    result = await handler.handle(body.to_dto())  # 1. request -> command, 2. run
    return schemas.TokensResponse.from_dto(result)  # 3. result -> response


@router.get("/me", response_model=schemas.UserResponse)
async def me(uid: UIDDep, handler: providers.GetCurrentUserQueryHandlerDep):
    result = await handler.handle(GetCurrentUserQuery(user_id=uid))
    return schemas.UserResponse.from_dto(result)
```

The route function contains **no business logic, no uow, no branching** beyond
building the DTO. Caller identity (`UIDDep`) and path params are passed into
`to_dto`/the query constructor (`body.to_dto(uid)` on `PATCH /me`). A query with
only an id may be built inline (`GetCurrentUserQuery(user_id=uid)`). Both command
**and** query handlers are invoked via `.handle(...)`. Commands with no response
body use `status_code=status.HTTP_204_NO_CONTENT` and return nothing
(`/change-password`, `/logout`, `/password-reset/*`).

## Schemas carry the conversions (Rule 10)

Base `Schema` (`shared/presentation/http/schemas.py`) is `pydantic.BaseModel`
with `ConfigDict(extra="forbid")`. `users/presentation/schemas.py`:

```python
class RegisterRequest(Schema):
    email: str
    password: str
    first_name: str
    last_name: str

    def to_dto(self) -> RegisterCommand:  # instance method
        return RegisterCommand(
            email=Email(self.email),  # wrap raw -> VO here
            password=self.password,
            first_name=self.first_name,
            last_name=self.last_name,
        )


class TokensResponse(Schema):
    access_token: str
    refresh_token: str
    token_type: str

    @classmethod
    def from_dto(cls, dto: AuthTokensResultDTO) -> TokensResponse:  # classmethod
        return cls(
            access_token=dto.access_token,
            refresh_token=dto.refresh_token,
            token_type=dto.token_type,
        )
```

The convertor contract. The rule of thumb: **`to_dto` is an instance method
because you already hold the source object (a request schema) and are converting
*it*; `from_dto`/`from_entity` are classmethods because you are *constructing* a
new object from another.**
- **request → command/query**: instance `to_dto(self)` on the request schema —
  wraps raw values into VOs (`Email(self.email)`). This is where the wire boundary
  meets the domain vocabulary.
- **result DTO → response**: `@classmethod from_dto(cls, dto)` on the response
  schema (`UserResponse.from_dto` unwraps `dto.id.value`).
- **entity → result DTO**: `@classmethod from_entity(...)` lives with the
  query/command in `<module>/application/` (see domain.md), not here.

Field-shape validation goes in pydantic field types / `@field_validator`
classmethods on the schema (cheap, request-shaped checks — e.g. `LoginRequest`
uses `EmailStr`/`SecretStr`). Business rules stay in the entity/handler. This repo
has **no `UNSET`/PATCH sentinel** convention — introduce one deliberately if a new
endpoint needs partial updates.

## Pagination

`shared/presentation/http/schemas.py` provides `PageQueryParams` (a `Schema`
with `page`/`page_size` bounds + `to_dto() -> PageParams`) and `PageResponse[T]`
with `@classmethod from_page(cls, page: Page[T])`. A list endpoint takes the
query params, hands `PageParams` to the query, and wraps the returned domain
`Page`: `return PageResponse.from_page(result)`.

## DI — manual, via `wiring.py` + per-module `providers.py`

No dishka/punq. Plain `Annotated[..., Depends(...)]` aliases in three places:

1. **Shared deps** — `shared/presentation/http/wiring.py`: `ContainerDep` (via
   `get_container`), `ConfigDep`, `CacheDep` (`RedisCache`), `EmailSenderDep`
   (`ConsoleEmailSender`). Only module-agnostic ports go here.
2. **Module adapters** — top half of `<module>/presentation/providers.py`: async
   factories pull from the container/config and return the module's infra impls
   typed to the port. `users/presentation/providers.py`:

   ```python
   async def get_uow(container: ContainerDep):
       return SAUserUnitOfWork(container.session_maker)


   UOWDep = Annotated[IUserUnitOfWork, Depends(get_uow)]


   async def get_tokens(container: ContainerDep):
       return JWTTokens(container.config.jwt)


   TokensDep = Annotated[ITokens, Depends(get_tokens)]
   ```

   plus `HasherDep` (`get_hasher` → a process-cached `PasslibHasher`) and
   `RefreshTokenDenylistDep` (`get_refresh_token_denylist`).
3. **Handlers** — bottom half of the same `providers.py`: an async factory takes
   the adapter deps and returns the handler; exposed as a `*HandlerDep` alias.

   ```python
   async def register_command_handler(uow: UOWDep, hasher: HasherDep, tokens: TokensDep):
       return RegisterCommandHandler(uow, hasher, tokens)


   RegisterCommandHandlerDep = Annotated[
       RegisterCommandHandler, Depends(register_command_handler)
   ]
   ```

Handlers receive dependencies **only through their constructor** — which is
exactly what lets tests construct them directly with fakes (Rule 12), and lets
API tests swap a factory via `app.dependency_overrides`.

## Auth dependency chain — `users/presentation/security.py`

A ladder of chained `Depends` built on `HTTPBearer(auto_error=False)`:
`get_token_payload` (raises `Unauthorized` if no credentials, decodes via
`TokensDep`, raises `InvalidToken` unless the token is an `ACCESS` token, and
rejects tokens issued before the user's logout cutoff via
`RefreshTokenDenylistDep`) → `get_current_user_id` / `get_current_role`, surfaced
as `TokenPayloadDep`, `UIDDep`, `RoleDep`. Role gating uses a factory:
`require_roles(*roles)` returns a guard that raises `Forbidden` if the caller's
role isn't allowed, exposed ready-made as
`AdminDep = Annotated[TokenPayload, Depends(require_roles(UserRole.ADMIN))]`.

**Other modules reuse it** — `users.presentation.security` is the one piece of
another module's presentation a module may import (CLAUDE.md module rules).
Endpoints take `UIDDep` for the caller id and put role guards where they belong
(an `AdminDep` param, or `dependencies=[Depends(require_roles(...))]` on the
router). Authorization about a *resource* (owner check) belongs in the handler;
coarse role gating belongs at the edge.

## Errors → HTTP (finishes Rule 7)

Status maps are per module and merged at boot:

- `shared/presentation/http/exceptions.py` holds `ERROR_STATUS` for the shared
  codes (`ApplicationErrorCode.*`, `DomainErrorCode.*`) and
  `register_exception_handlers(app, *module_statuses)`.
- Each module exports its own map from `<module>/presentation/errors.py`:

  ```python
  # users/presentation/errors.py
  ERROR_STATUS: dict[StrEnum, int] = {
      UserErrorCode.INVALID_TOKEN: status.HTTP_401_UNAUTHORIZED,
      UserErrorCode.EXPIRED_TOKEN: status.HTTP_401_UNAUTHORIZED,
      UserErrorCode.INVALID_CREDENTIALS: status.HTTP_401_UNAUTHORIZED,
      UserErrorCode.USER_NOT_FOUND: status.HTTP_404_NOT_FOUND,
      UserErrorCode.USER_ALREADY_EXISTS: status.HTTP_409_CONFLICT,
  }
  ```

- `main.py` passes every module map to `create_app(error_statuses=[...])`.

`register_exception_handlers` merges the maps and runs a **boot guard**: it walks
every imported `ApplicationError`/`DomainError` subclass, collects the enum of
each `code`, and raises `RuntimeError("Unmapped error codes: …")` if any member
is missing. Two registered handlers serialize to
`{"error": {"code": ..., "extra": ...}}`; 401 responses also get a
`WWW-Authenticate: Bearer` header. **Every new error code must get a row in its
module's `errors.py`, and that map must be registered in `main.py`,** or the app
won't boot.

## The app factory and the composition root

`shared/presentation/http/app.py`'s `create_app(*, api_routers, root_routers=(),
error_statuses=())` builds the app: `/docs`/`/redoc`/`/openapi.json` disabled in
prod, every `api_routers` entry under an `/api/v1` prefix, every `root_routers`
entry unprefixed (`/health`, `/ready`), exception handlers + boot guard, CORS,
`RequestIDMiddleware` (outermost), and `setup_api_observability`. The lifespan
(`shared/presentation/http/lifespan.py`) creates and binds the container.

`src/main.py` is the **only** place that knows every module:

```python
app = create_app(
    api_routers=[users_router],
    root_routers=[health_router],
    error_statuses=[USERS_ERROR_STATUS],
)
```

A new module's router goes into `api_routers` (or `root_routers`) and its
`ERROR_STATUS` into `error_statuses`. `make run` serves `main:app`.

## Checklist for a new endpoint

- [ ] Route body is build-DTO → call handler → convert response; nothing else.
- [ ] `to_dto` on the request schema wraps raw values into VOs.
- [ ] `from_dto` classmethod on the response schema.
- [ ] Handler injected via the module's `providers.py` `*Dep`; new adapters added
      to the same `providers.py` (or `shared/presentation/http/wiring.py` if
      module-agnostic).
- [ ] `UIDDep` for caller id; role guard via `require_roles`/`AdminDep`; resource
      authz in the handler.
- [ ] Router in `main.py`'s `api_routers`; every new error code mapped in the
      module's `presentation/errors.py`, and that map in `error_statuses`.
