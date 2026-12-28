from typing import Annotated

from autodeploy.projects.core.application.handlers.applications import (
    ControlApplicationCommandHandler,
    CreateApplicationCommandHandler,
    DeleteApplicationCommandHandler,
    GetApplicationQueryHandler,
    GetContainerLogsQueryHandler,
    UpdateApplicationCommandHandler,
)
from autodeploy.projects.core.application.handlers.environments import (
    CreateEnvironmentCommandHandler,
    DeleteEnvironmentCommandHandler,
    SetPreviewsCommandHandler,
)
from autodeploy.projects.core.application.handlers.members import (
    ListMembersQueryHandler,
    RemoveMemberCommandHandler,
    SetMemberCommandHandler,
)
from autodeploy.projects.core.application.handlers.projects import (
    CreateProjectCommandHandler,
    DeleteProjectCommandHandler,
    GetProjectQueryHandler,
    ListProjectsQueryHandler,
    UpdateProjectCommandHandler,
)
from autodeploy.projects.core.application.handlers.variables import (
    ImportVariablesCommandHandler,
    ListVariablesQueryHandler,
    ReplaceVariablesCommandHandler,
)
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.infrastructure.jobs import WorkerCalls
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork

ListProjects = Annotated[ListProjectsQueryHandler, provide(lambda: ListProjectsQueryHandler(SAUnitOfWork()))]
GetProject = Annotated[GetProjectQueryHandler, provide(lambda: GetProjectQueryHandler(SAUnitOfWork()))]
CreateProject = Annotated[
    CreateProjectCommandHandler, provide(lambda: CreateProjectCommandHandler(SAUnitOfWork()))
]
UpdateProject = Annotated[
    UpdateProjectCommandHandler, provide(lambda: UpdateProjectCommandHandler(SAUnitOfWork()))
]
DeleteProject = Annotated[
    DeleteProjectCommandHandler, provide(lambda: DeleteProjectCommandHandler(SAUnitOfWork()))
]
CreateEnvironment = Annotated[
    CreateEnvironmentCommandHandler, provide(lambda: CreateEnvironmentCommandHandler(SAUnitOfWork()))
]
SetPreviews = Annotated[SetPreviewsCommandHandler, provide(lambda: SetPreviewsCommandHandler(SAUnitOfWork()))]
DeleteEnvironment = Annotated[
    DeleteEnvironmentCommandHandler, provide(lambda: DeleteEnvironmentCommandHandler(SAUnitOfWork()))
]
CreateApplication = Annotated[
    CreateApplicationCommandHandler, provide(lambda: CreateApplicationCommandHandler(SAUnitOfWork()))
]
GetApplication = Annotated[
    GetApplicationQueryHandler, provide(lambda: GetApplicationQueryHandler(SAUnitOfWork()))
]
UpdateApplication = Annotated[
    UpdateApplicationCommandHandler, provide(lambda: UpdateApplicationCommandHandler(SAUnitOfWork()))
]
DeleteApplication = Annotated[
    DeleteApplicationCommandHandler, provide(lambda: DeleteApplicationCommandHandler(SAUnitOfWork()))
]
ControlApplication = Annotated[
    ControlApplicationCommandHandler, provide(lambda: ControlApplicationCommandHandler(SAUnitOfWork()))
]
GetContainerLogs = Annotated[
    GetContainerLogsQueryHandler,
    provide(lambda: GetContainerLogsQueryHandler(SAUnitOfWork(), WorkerCalls())),
]
ListVariables = Annotated[
    ListVariablesQueryHandler, provide(lambda: ListVariablesQueryHandler(SAUnitOfWork(), get_cipher()))
]
ReplaceVariables = Annotated[
    ReplaceVariablesCommandHandler,
    provide(lambda: ReplaceVariablesCommandHandler(SAUnitOfWork(), get_cipher())),
]
ImportVariables = Annotated[
    ImportVariablesCommandHandler,
    provide(lambda: ImportVariablesCommandHandler(SAUnitOfWork(), get_cipher())),
]
ListMembers = Annotated[ListMembersQueryHandler, provide(lambda: ListMembersQueryHandler(SAUnitOfWork()))]
SetMember = Annotated[SetMemberCommandHandler, provide(lambda: SetMemberCommandHandler(SAUnitOfWork()))]
RemoveMember = Annotated[
    RemoveMemberCommandHandler, provide(lambda: RemoveMemberCommandHandler(SAUnitOfWork()))
]
