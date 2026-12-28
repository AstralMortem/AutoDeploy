from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from autodeploy.identity.core.application.commands import (
    DeleteApiTokenCommand,
    DeleteUserCommand,
    LogoutCommand,
)
from autodeploy.identity.core.application.queries import (
    GetSettingsQuery,
    GetSetupStateQuery,
    ListApiTokensQuery,
    ListUsersQuery,
)
from autodeploy.identity.core.domain.entities import SESSION_LIFETIME
from autodeploy.identity.core.domain.ids import ApiTokenID, UserID
from autodeploy.identity.presentation import providers
from autodeploy.identity.presentation.schemas import (
    ApiTokenIn,
    ApiTokenOut,
    CreatedApiToken,
    LoginIn,
    PasswordIn,
    PlatformSettings,
    RoleIn,
    SetupIn,
    SetupState,
    UserIn,
    UserOut,
)
from autodeploy.identity.presentation.security import (
    COOKIE,
    CurrentSession,
    CurrentUser,
    current_session,
    current_user,
    require_admin,
)
from autodeploy.shared.presentation.http.openapi import errors

router = APIRouter()
# Otherwise an administrator's leaked token could create a user that stays after the token is deleted.
_change_users = [Depends(require_admin), Depends(current_session)]


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


@router.get("/setup", tags=["setup"], summary="Whether setup is still needed")
async def setup_state(handler: providers.GetSetupState) -> SetupState:
    """Public. `needed` is true until the first administrator exists."""
    return SetupState.from_dto(await handler.handle(GetSetupStateQuery()))


@router.post(
    "/setup",
    tags=["setup"],
    status_code=201,
    summary="Create the first administrator",
    responses=errors({403: "The setup token is wrong", 409: "Setup is already complete"}),
)
async def run_setup(
    body: SetupIn, request: Request, response: Response, handler: providers.RunSetup
) -> UserOut:
    """Public, and works once. Needs the one-time token that the installer printed. Answers with a session
    cookie."""
    result = await handler.handle(body.to_dto())
    _set_cookie(request, response, result.token)
    return UserOut.from_dto(result.user)


@router.post(
    "/auth/login",
    tags=["auth"],
    summary="Sign in",
    responses=errors({401: "Wrong email or password", 429: "Too many failed attempts. Wait 15 minutes"}),
)
async def login(body: LoginIn, request: Request, response: Response, handler: providers.Login) -> UserOut:
    """Public. Sets a session cookie that lasts 30 days. Scripts use an API token instead."""
    result = await handler.handle(body.to_dto(ip=request.client.host if request.client else "unknown"))
    _set_cookie(request, response, result.token)
    return UserOut.from_dto(result.user)


@router.post(
    "/auth/logout",
    tags=["auth"],
    status_code=204,
    summary="Sign out",
    responses=errors({401: "Not signed in"}),
)
async def logout(session: CurrentSession, response: Response, handler: providers.Logout) -> None:
    """Ends this session. Needs a signed-in browser: API tokens are refused."""
    await handler.handle(LogoutCommand(session.session_id))
    response.delete_cookie(COOKIE)


@router.get("/auth/me", tags=["auth"], summary="Who am I")
async def me(user: CurrentUser) -> UserOut:
    """The user behind the session or API token. Useful to check a token."""
    return UserOut.from_dto(user)


@router.post(
    "/auth/password",
    tags=["auth"],
    status_code=204,
    summary="Change the own password",
    responses=errors({401: "Not signed in", 403: "The current password is wrong"}),
)
async def change_password(
    body: PasswordIn, session: CurrentSession, handler: providers.ChangePassword
) -> None:
    """Signs out all other sessions. API tokens stay valid. Needs a signed-in browser: API tokens are
    refused."""
    await handler.handle(body.to_dto(session))


@router.get(
    "/users",
    tags=["users"],
    dependencies=[Depends(require_admin)],
    summary="List users",
    responses=errors({403: "Administrators only."}),
)
async def list_users(handler: providers.ListUsers) -> list[UserOut]:
    """Administrators only."""
    return [UserOut.from_dto(user) for user in await handler.handle(ListUsersQuery())]


@router.post(
    "/users",
    tags=["users"],
    status_code=201,
    dependencies=_change_users,
    summary="Create a user",
    responses=errors({409: "The email is already used"}),
)
async def create_user(body: UserIn, handler: providers.CreateUser) -> UserOut:
    """Administrators only. Needs a signed-in browser: API tokens are refused."""
    return UserOut.from_dto(await handler.handle(body.to_dto()))


@router.patch(
    "/users/{user_id}",
    tags=["users"],
    dependencies=_change_users,
    summary="Change the role of a user",
    responses=errors({409: "This is the only administrator"}),
)
async def change_role(user_id: UUID, body: RoleIn, handler: providers.ChangeRole) -> UserOut:
    """Administrators only. Needs a signed-in browser: API tokens are refused."""
    return UserOut.from_dto(await handler.handle(body.to_dto(user_id)))


@router.delete(
    "/users/{user_id}",
    tags=["users"],
    status_code=204,
    dependencies=_change_users,
    summary="Delete a user",
    responses=errors({409: "This is the only administrator"}),
)
async def delete_user(user_id: UUID, handler: providers.DeleteUser) -> None:
    """Ends the user's sessions and deletes their API tokens. Administrators only. Needs a signed-in
    browser: API tokens are refused."""
    await handler.handle(DeleteUserCommand(UserID(user_id)))


@router.get(
    "/tokens", tags=["tokens"], dependencies=[Depends(current_user)], summary="List the own API tokens"
)
async def list_tokens(session: CurrentSession, handler: providers.ListApiTokens) -> list[ApiTokenOut]:
    """Without the tokens themselves: those are shown once, when they are created. Needs a signed-in
    browser: API tokens are refused."""
    tokens = await handler.handle(ListApiTokensQuery(session.user_id))
    return [ApiTokenOut.from_dto(token) for token in tokens]


@router.post(
    "/tokens",
    tags=["tokens"],
    status_code=201,
    dependencies=[Depends(current_user)],
    summary="Create an API token",
)
async def create_token(
    body: ApiTokenIn, session: CurrentSession, handler: providers.CreateApiToken
) -> CreatedApiToken:
    """The answer is the only one that has the token. It acts as you: a later change of your role
    applies to it as well. Needs a signed-in browser: API tokens are refused."""
    return CreatedApiToken.from_dto(await handler.handle(body.to_dto(session)))


@router.delete(
    "/tokens/{token_id}",
    tags=["tokens"],
    status_code=204,
    dependencies=[Depends(current_user)],
    summary="Delete an API token",
)
async def delete_token(token_id: UUID, session: CurrentSession, handler: providers.DeleteApiToken) -> None:
    """Whatever uses it loses access at once. Needs a signed-in browser: API tokens are refused."""
    await handler.handle(DeleteApiTokenCommand(session.user_id, ApiTokenID(token_id)))


@router.get(
    "/settings", tags=["settings"], dependencies=[Depends(current_user)], summary="Read the platform settings"
)
async def read_settings(handler: providers.GetSettings) -> PlatformSettings:
    """The domains and the address of the server."""
    return PlatformSettings.from_dto(await handler.handle(GetSettingsQuery()))


@router.put(
    "/settings",
    tags=["settings"],
    dependencies=[Depends(require_admin)],
    summary="Replace the platform settings",
)
async def update_settings(body: PlatformSettings, handler: providers.SaveSettings) -> PlatformSettings:
    """Sends all of them: what is missing gets its default. Administrators only."""
    await handler.handle(body.to_dto())
    return body
