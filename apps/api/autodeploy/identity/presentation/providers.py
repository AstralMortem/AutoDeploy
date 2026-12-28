from typing import Annotated

from autodeploy.identity.core.application.handlers.api_tokens import (
    CreateApiTokenCommandHandler,
    DeleteApiTokenCommandHandler,
    ListApiTokensQueryHandler,
    UseApiTokenCommandHandler,
)
from autodeploy.identity.core.application.handlers.sessions import (
    ChangePasswordCommandHandler,
    GetSessionQueryHandler,
    LoginCommandHandler,
    LogoutCommandHandler,
)
from autodeploy.identity.core.application.handlers.settings import (
    GetSettingsQueryHandler,
    SaveSettingsCommandHandler,
)
from autodeploy.identity.core.application.handlers.setup import (
    GetSetupStateQueryHandler,
    RunSetupCommandHandler,
)
from autodeploy.identity.core.application.handlers.users import (
    ChangeRoleCommandHandler,
    CreateUserCommandHandler,
    DeleteUserCommandHandler,
    ListUsersQueryHandler,
)
from autodeploy.identity.infrastructure.hasher import get_hasher
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork


def _run_setup() -> RunSetupCommandHandler:
    return RunSetupCommandHandler(SAUnitOfWork(), get_hasher(), get_config().setup_token.get_secret_value())


GetSetupState = Annotated[
    GetSetupStateQueryHandler, provide(lambda: GetSetupStateQueryHandler(SAUnitOfWork()))
]
RunSetup = Annotated[RunSetupCommandHandler, provide(_run_setup)]
GetSession = Annotated[GetSessionQueryHandler, provide(lambda: GetSessionQueryHandler(SAUnitOfWork()))]
Login = Annotated[LoginCommandHandler, provide(lambda: LoginCommandHandler(SAUnitOfWork(), get_hasher()))]
Logout = Annotated[LogoutCommandHandler, provide(lambda: LogoutCommandHandler(SAUnitOfWork()))]
ChangePassword = Annotated[
    ChangePasswordCommandHandler,
    provide(lambda: ChangePasswordCommandHandler(SAUnitOfWork(), get_hasher())),
]
ListUsers = Annotated[ListUsersQueryHandler, provide(lambda: ListUsersQueryHandler(SAUnitOfWork()))]
CreateUser = Annotated[
    CreateUserCommandHandler, provide(lambda: CreateUserCommandHandler(SAUnitOfWork(), get_hasher()))
]
ChangeRole = Annotated[ChangeRoleCommandHandler, provide(lambda: ChangeRoleCommandHandler(SAUnitOfWork()))]
DeleteUser = Annotated[DeleteUserCommandHandler, provide(lambda: DeleteUserCommandHandler(SAUnitOfWork()))]
GetSettings = Annotated[GetSettingsQueryHandler, provide(lambda: GetSettingsQueryHandler(SAUnitOfWork()))]
SaveSettings = Annotated[
    SaveSettingsCommandHandler, provide(lambda: SaveSettingsCommandHandler(SAUnitOfWork()))
]
ListApiTokens = Annotated[
    ListApiTokensQueryHandler, provide(lambda: ListApiTokensQueryHandler(SAUnitOfWork()))
]
CreateApiToken = Annotated[
    CreateApiTokenCommandHandler, provide(lambda: CreateApiTokenCommandHandler(SAUnitOfWork()))
]
UseApiToken = Annotated[UseApiTokenCommandHandler, provide(lambda: UseApiTokenCommandHandler(SAUnitOfWork()))]
DeleteApiToken = Annotated[
    DeleteApiTokenCommandHandler, provide(lambda: DeleteApiTokenCommandHandler(SAUnitOfWork()))
]
