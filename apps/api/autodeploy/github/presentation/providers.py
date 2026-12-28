from typing import Annotated

from autodeploy.github.core.application.handlers.app import (
    DisconnectCommandHandler,
    FinishManifestCommandHandler,
    GetGitHubStatusQueryHandler,
    ListBranchesQueryHandler,
    ListCommitsQueryHandler,
    ListRepositoriesQueryHandler,
    StartManifestCommandHandler,
    SyncInstallationsCommandHandler,
)
from autodeploy.github.core.application.handlers.blueprints import (
    ApplyBlueprintCommandHandler,
    CreateFromBlueprintCommandHandler,
    ExportEnvironmentQueryHandler,
    GetEnvironmentContentQueryHandler,
    ReadBlueprintQueryHandler,
)
from autodeploy.github.core.application.handlers.webhooks import ReceiveWebhookCommandHandler
from autodeploy.github.infrastructure.client import get_github
from autodeploy.resources.presentation.providers import get_providers
from autodeploy.shared.infrastructure.crypto import get_cipher
from autodeploy.shared.presentation.http.wiring import provide
from autodeploy.unit_of_work import SAUnitOfWork

__all__ = ["get_github"]  # deployments clone with its tokens

GetStatus = Annotated[
    GetGitHubStatusQueryHandler, provide(lambda: GetGitHubStatusQueryHandler(SAUnitOfWork()))
]
StartManifest = Annotated[
    StartManifestCommandHandler, provide(lambda: StartManifestCommandHandler(SAUnitOfWork()))
]
FinishManifest = Annotated[
    FinishManifestCommandHandler,
    provide(lambda: FinishManifestCommandHandler(SAUnitOfWork(), get_github(), get_cipher())),
]
Disconnect = Annotated[DisconnectCommandHandler, provide(lambda: DisconnectCommandHandler(SAUnitOfWork()))]
SyncInstallations = Annotated[
    SyncInstallationsCommandHandler,
    provide(lambda: SyncInstallationsCommandHandler(SAUnitOfWork(), get_github())),
]
ListRepositories = Annotated[
    ListRepositoriesQueryHandler,
    provide(lambda: ListRepositoriesQueryHandler(SAUnitOfWork(), get_github())),
]
ListBranches = Annotated[
    ListBranchesQueryHandler, provide(lambda: ListBranchesQueryHandler(SAUnitOfWork(), get_github()))
]
ListCommits = Annotated[
    ListCommitsQueryHandler, provide(lambda: ListCommitsQueryHandler(SAUnitOfWork(), get_github()))
]
ReadBlueprint = Annotated[
    ReadBlueprintQueryHandler, provide(lambda: ReadBlueprintQueryHandler(SAUnitOfWork(), get_github()))
]
CreateFromBlueprint = Annotated[
    CreateFromBlueprintCommandHandler,
    provide(lambda: CreateFromBlueprintCommandHandler(SAUnitOfWork(), get_providers(), get_cipher())),
]
ApplyBlueprint = Annotated[
    ApplyBlueprintCommandHandler,
    provide(lambda: ApplyBlueprintCommandHandler(SAUnitOfWork(), get_providers(), get_cipher())),
]
GetEnvironmentContent = Annotated[
    GetEnvironmentContentQueryHandler, provide(lambda: GetEnvironmentContentQueryHandler(SAUnitOfWork()))
]
ExportEnvironment = Annotated[
    ExportEnvironmentQueryHandler,
    provide(lambda: ExportEnvironmentQueryHandler(SAUnitOfWork(), get_cipher())),
]
ReceiveWebhook = Annotated[
    ReceiveWebhookCommandHandler,
    provide(lambda: ReceiveWebhookCommandHandler(SAUnitOfWork(), get_cipher())),
]
