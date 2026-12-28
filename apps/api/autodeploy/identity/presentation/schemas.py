from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, IPvAnyAddress

from autodeploy.identity.core.application.commands import (
    ChangePasswordCommand,
    ChangeRoleCommand,
    CreateApiTokenCommand,
    CreateUserCommand,
    LoginCommand,
    RunSetupCommand,
    SaveSettingsCommand,
)
from autodeploy.identity.core.application.queries import SessionResultDTO
from autodeploy.identity.core.domain.enums import Role as DomainRole
from autodeploy.identity.core.domain.ids import UserID
from autodeploy.identity.core.domain.settings import PlatformSettings as PlatformSettingsDocument
from autodeploy.identity.core.domain.value_objects import Email
from autodeploy.shared.presentation.http.schemas import Hostname, Response

Role = Literal["admin", "member"]
Password = Annotated[str, Field(min_length=10, max_length=256)]


class UserOut(Response):
    id: UUID
    email: str
    role: Role
    created_at: datetime


class SetupState(Response):
    needed: bool
    platform_name: str


class SetupIn(BaseModel):
    token: str
    email: EmailStr
    password: Password
    platform_name: str = Field(default="AutoDeploy", min_length=1, max_length=64)

    def to_dto(self) -> RunSetupCommand:
        return RunSetupCommand(
            setup_token=self.token,
            email=Email(self.email),
            password=self.password,
            platform_name=self.platform_name,
        )


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)

    def to_dto(self, ip: str) -> LoginCommand:
        return LoginCommand(email=Email(self.email), password=self.password, ip=ip)


class PasswordIn(BaseModel):
    current: str = Field(max_length=256)
    new: Password

    def to_dto(self, session: SessionResultDTO) -> ChangePasswordCommand:
        return ChangePasswordCommand(
            user_id=session.user_id, session_id=session.session_id, current=self.current, new=self.new
        )


class UserIn(BaseModel):
    email: EmailStr
    password: Password
    role: Role

    def to_dto(self) -> CreateUserCommand:
        return CreateUserCommand(email=Email(self.email), password=self.password, role=DomainRole(self.role))


class RoleIn(BaseModel):
    role: Role

    def to_dto(self, user_id: UUID) -> ChangeRoleCommand:
        return ChangeRoleCommand(user_id=UserID(user_id), role=DomainRole(self.role))


class ApiTokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    read_only: bool = True
    # Empty: valid until it is deleted.
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)

    def to_dto(self, session: SessionResultDTO) -> CreateApiTokenCommand:
        return CreateApiTokenCommand(
            user_id=session.user_id,
            name=self.name,
            read_only=self.read_only,
            lifetime=timedelta(days=self.expires_in_days) if self.expires_in_days else None,
        )


class ApiTokenOut(Response):
    id: UUID
    name: str
    read_only: bool
    expires_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class CreatedApiToken(Response):
    details: ApiTokenOut
    token: str  # the only time it is shown


class PlatformSettings(Response):
    platform_name: str = Field(default="AutoDeploy", min_length=1, max_length=64)
    platform_domain: Hostname | None = None
    apps_domain: Hostname | None = None
    server_ip: IPvAnyAddress | None = None

    def to_dto(self) -> SaveSettingsCommand:
        return SaveSettingsCommand(PlatformSettingsDocument(**self.model_dump(mode="json")))
