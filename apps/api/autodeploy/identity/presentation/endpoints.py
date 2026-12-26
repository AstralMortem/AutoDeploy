from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from autodeploy.identity.core.application.commands import DeleteUserCommand, LogoutCommand
from autodeploy.identity.core.application.queries import GetSettingsQuery, GetSetupStateQuery, ListUsersQuery
from autodeploy.identity.core.domain.entities import SESSION_LIFETIME
from autodeploy.identity.core.domain.ids import UserID
from autodeploy.identity.presentation import providers
from autodeploy.identity.presentation.schemas import (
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
    current_user,
    require_admin,
)

router = APIRouter()


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


@router.get("/setup", tags=["setup"])
async def setup_state(handler: providers.GetSetupState) -> SetupState:
    return SetupState.from_dto(await handler.handle(GetSetupStateQuery()))


@router.post("/setup", tags=["setup"], status_code=201)
async def run_setup(
    body: SetupIn, request: Request, response: Response, handler: providers.RunSetup
) -> UserOut:
    result = await handler.handle(body.to_dto())
    _set_cookie(request, response, result.token)
    return UserOut.from_dto(result.user)


@router.post("/auth/login", tags=["auth"])
async def login(body: LoginIn, request: Request, response: Response, handler: providers.Login) -> UserOut:
    result = await handler.handle(body.to_dto(ip=request.client.host if request.client else "unknown"))
    _set_cookie(request, response, result.token)
    return UserOut.from_dto(result.user)


@router.post("/auth/logout", tags=["auth"], status_code=204)
async def logout(session: CurrentSession, response: Response, handler: providers.Logout) -> None:
    await handler.handle(LogoutCommand(session.session_id))
    response.delete_cookie(COOKIE)


@router.get("/auth/me", tags=["auth"])
async def me(user: CurrentUser) -> UserOut:
    return UserOut.from_dto(user)


@router.post("/auth/password", tags=["auth"], status_code=204)
async def change_password(
    body: PasswordIn, session: CurrentSession, handler: providers.ChangePassword
) -> None:
    await handler.handle(body.to_dto(session))


@router.get("/users", tags=["users"], dependencies=[Depends(require_admin)])
async def list_users(handler: providers.ListUsers) -> list[UserOut]:
    return [UserOut.from_dto(user) for user in await handler.handle(ListUsersQuery())]


@router.post("/users", tags=["users"], status_code=201, dependencies=[Depends(require_admin)])
async def create_user(body: UserIn, handler: providers.CreateUser) -> UserOut:
    return UserOut.from_dto(await handler.handle(body.to_dto()))


@router.patch("/users/{user_id}", tags=["users"], dependencies=[Depends(require_admin)])
async def change_role(user_id: UUID, body: RoleIn, handler: providers.ChangeRole) -> UserOut:
    return UserOut.from_dto(await handler.handle(body.to_dto(user_id)))


@router.delete("/users/{user_id}", tags=["users"], status_code=204, dependencies=[Depends(require_admin)])
async def delete_user(user_id: UUID, handler: providers.DeleteUser) -> None:
    await handler.handle(DeleteUserCommand(UserID(user_id)))


@router.get("/settings", tags=["settings"], dependencies=[Depends(current_user)])
async def read_settings(handler: providers.GetSettings) -> PlatformSettings:
    return PlatformSettings.from_dto(await handler.handle(GetSettingsQuery()))


@router.put("/settings", tags=["settings"], dependencies=[Depends(require_admin)])
async def update_settings(body: PlatformSettings, handler: providers.SaveSettings) -> PlatformSettings:
    await handler.handle(body.to_dto())
    return body
