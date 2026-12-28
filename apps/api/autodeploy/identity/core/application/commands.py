from dataclasses import dataclass, field
from datetime import timedelta

from autodeploy.identity.core.application.queries import ApiTokenResultDTO, UserResultDTO
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.core.domain.ids import ApiTokenID, SessionID, UserID
from autodeploy.identity.core.domain.settings import PlatformSettings
from autodeploy.identity.core.domain.value_objects import Email
from autodeploy.shared.core.application.commands import Command, CommandResultDTO


@dataclass(slots=True, frozen=True)
class RunSetupCommand(Command):
    setup_token: str = field(repr=False)
    email: Email
    password: str = field(repr=False)
    platform_name: str


@dataclass(slots=True, frozen=True)
class LoginCommand(Command):
    email: Email
    password: str = field(repr=False)
    ip: str


@dataclass(slots=True, frozen=True)
class LogoutCommand(Command):
    session_id: SessionID


@dataclass(slots=True, frozen=True)
class ChangePasswordCommand(Command):
    user_id: UserID
    session_id: SessionID
    current: str = field(repr=False)
    new: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class CreateUserCommand(Command):
    email: Email
    password: str = field(repr=False)
    role: Role


@dataclass(slots=True, frozen=True)
class ChangeRoleCommand(Command):
    user_id: UserID
    role: Role


@dataclass(slots=True, frozen=True)
class DeleteUserCommand(Command):
    user_id: UserID


@dataclass(slots=True, frozen=True)
class SaveSettingsCommand(Command):
    settings: PlatformSettings


@dataclass(slots=True, frozen=True)
class PurgeSessionsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class CreateApiTokenCommand(Command):
    user_id: UserID
    name: str
    read_only: bool
    lifetime: timedelta | None


@dataclass(slots=True, frozen=True)
class UseApiTokenCommand(Command):
    token: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class DeleteApiTokenCommand(Command):
    user_id: UserID
    token_id: ApiTokenID


@dataclass(slots=True, frozen=True)
class SignedInResultDTO(CommandResultDTO):
    user: UserResultDTO
    token: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class CreatedApiTokenResultDTO(CommandResultDTO):
    details: ApiTokenResultDTO
    token: str = field(repr=False)
