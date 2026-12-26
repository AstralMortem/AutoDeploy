from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select

from autodeploy.core.db import Db, get_or_404
from autodeploy.identity import service
from autodeploy.identity.auth import COOKIE, AdminUser, CurrentSession, CurrentUser, require_admin
from autodeploy.identity.models import Role, User
from autodeploy.identity.settings import PlatformSettings, load_settings, save

router = APIRouter()

Password = Annotated[str, Field(min_length=10, max_length=256)]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: Role
    created_at: datetime


class SetupState(BaseModel):
    needed: bool
    platform_name: str


class SetupIn(BaseModel):
    token: str
    email: EmailStr
    password: Password
    platform_name: str = Field(default="AutoDeploy", min_length=1, max_length=64)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)


class PasswordIn(BaseModel):
    current: str = Field(max_length=256)
    new: Password


class UserIn(BaseModel):
    email: EmailStr
    password: Password
    role: Role


class RoleIn(BaseModel):
    role: Role


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(service.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )


@router.get("/setup", tags=["setup"])
async def setup_state(db: Db) -> SetupState:
    settings = await load_settings(db)
    return SetupState(needed=await service.setup_needed(db), platform_name=settings.platform_name)


@router.post("/setup", tags=["setup"], status_code=201)
async def run_setup(body: SetupIn, request: Request, response: Response, db: Db) -> UserOut:
    user = await service.create_first_admin(db, body.token, body.email, body.password)
    await save(db, "platform", PlatformSettings(platform_name=body.platform_name))
    _set_cookie(request, response, await service.start_session(db, user))
    return UserOut.model_validate(user)


@router.post("/auth/login", tags=["auth"])
async def login(body: LoginIn, request: Request, response: Response, db: Db) -> UserOut:
    ip = request.client.host if request.client else "unknown"
    user = await service.login(db, body.email, body.password, ip)
    _set_cookie(request, response, await service.start_session(db, user))
    return UserOut.model_validate(user)


@router.post("/auth/logout", tags=["auth"], status_code=204)
async def logout(session: CurrentSession, response: Response, db: Db) -> None:
    await db.delete(session)
    response.delete_cookie(COOKIE)


@router.get("/auth/me", tags=["auth"])
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/auth/password", tags=["auth"], status_code=204)
async def change_password(body: PasswordIn, session: CurrentSession, db: Db) -> None:
    await service.change_password(db, session.user, body.current, body.new, session)


@router.get("/users", tags=["users"], dependencies=[Depends(require_admin)])
async def list_users(db: Db) -> list[UserOut]:
    return [UserOut.model_validate(user) for user in await db.scalars(select(User).order_by(User.created_at))]


@router.post("/users", tags=["users"], status_code=201, dependencies=[Depends(require_admin)])
async def create_user(body: UserIn, db: Db) -> UserOut:
    return UserOut.model_validate(await service.create_user(db, body.email, body.password, body.role))


@router.patch("/users/{user_id}", tags=["users"])
async def change_role(user_id: UUID, body: RoleIn, _: AdminUser, db: Db) -> UserOut:
    user = await get_or_404(db, User, user_id)
    if body.role != "admin":
        await service.ensure_other_admin(db, user)
    user.role = body.role
    return UserOut.model_validate(user)


@router.delete("/users/{user_id}", tags=["users"], status_code=204)
async def delete_user(user_id: UUID, _: AdminUser, db: Db) -> None:
    user = await get_or_404(db, User, user_id)
    await service.ensure_other_admin(db, user)
    await db.delete(user)


@router.get("/settings", tags=["settings"])
async def read_settings(_: CurrentUser, db: Db) -> PlatformSettings:
    return await load_settings(db)


@router.put("/settings", tags=["settings"], dependencies=[Depends(require_admin)])
async def update_settings(body: PlatformSettings, db: Db) -> PlatformSettings:
    await save(db, "platform", body)
    return body
