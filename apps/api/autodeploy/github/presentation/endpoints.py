from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from autodeploy.github.core.application.commands import (
    ApplyBlueprintCommand,
    CreateFromBlueprintCommand,
    DisconnectCommand,
    ReceiveWebhookCommand,
    StartManifestCommand,
    SyncInstallationsCommand,
)
from autodeploy.github.core.application.exceptions import InvalidWebhook
from autodeploy.github.core.application.handlers.blueprints import ReadBlueprintQueryHandler
from autodeploy.github.core.application.queries import (
    ExportEnvironmentQuery,
    GetEnvironmentContentQuery,
    GetGitHubStatusQuery,
    ListBranchesQuery,
    ListCommitsQuery,
    ListRepositoriesQuery,
    ReadBlueprintQuery,
)
from autodeploy.github.core.domain.entities import InstallationID
from autodeploy.github.presentation import catalog, compose, providers
from autodeploy.github.presentation.blueprint import (
    Blueprint,
    BlueprintIn,
    BlueprintOut,
    CreatedProject,
    ProjectFromBlueprint,
    RepositoryRef,
)
from autodeploy.github.presentation.compose import ComposeImport
from autodeploy.github.presentation.schemas import CodeIn, CommitOut, GitHubStatus, Manifest, RepositoryOut
from autodeploy.identity.core.domain.enums import Role
from autodeploy.identity.presentation.security import CurrentUser, current_user, require_admin
from autodeploy.observability.presentation.exchange import ImportIn
from autodeploy.projects.core.domain.ids import EnvironmentID
from autodeploy.resources.presentation.providers import get_providers
from autodeploy.shared.presentation.http.openapi import errors
from autodeploy.shared.presentation.http.schemas import Repository, download

router = APIRouter(prefix="/github", tags=["github"])
catalog_router = APIRouter(prefix="/catalog", tags=["catalog"])
_user = [Depends(current_user)]
_admin = [Depends(require_admin)]

MAX_BODY = 25 * 1024**2  # GitHub's own limit


@router.get("", dependencies=_user, summary="State of the GitHub connection")
async def status(handler: providers.GetStatus) -> GitHubStatus:
    """With the installations and the newest 20 webhooks."""
    return GitHubStatus.from_dto(await handler.handle(GetGitHubStatusQuery()))


@router.post(
    "/manifest",
    dependencies=_admin,
    summary="Start to connect GitHub",
    responses=errors({409: "No panel domain is set"}),
)
async def manifest(handler: providers.StartManifest, organization: str | None = None) -> Manifest:
    """The browser posts `manifest` to `url`. Administrators only."""
    return Manifest.from_dto(await handler.handle(StartManifestCommand(organization)))


@router.post(
    "/app",
    status_code=204,
    dependencies=_admin,
    summary="Finish connecting GitHub",
    responses=errors({502: "GitHub did not accept the code"}),
)
async def finish(body: CodeIn, handler: providers.FinishManifest) -> None:
    """With the code and state that GitHub sends back. Administrators only."""
    await handler.handle(body.to_dto())


@router.delete("/app", status_code=204, dependencies=_admin, summary="Disconnect GitHub")
async def disconnect(handler: providers.Disconnect) -> None:
    """Pushes stop deploying. The App stays on GitHub until it is deleted there. Administrators only."""
    await handler.handle(DisconnectCommand())


@router.post(
    "/sync",
    status_code=204,
    dependencies=_user,
    summary="Refresh the installations",
    responses=errors({409: "GitHub is not connected", 502: "GitHub did not answer"}),
)
async def sync(handler: providers.SyncInstallations) -> None:
    """Asks GitHub where the App is installed."""
    await handler.handle(SyncInstallationsCommand())


@router.get(
    "/repositories",
    dependencies=_user,
    summary="List repositories",
    responses=errors({502: "GitHub did not answer"}),
)
async def repositories(handler: providers.ListRepositories) -> list[RepositoryOut]:
    """All that the GitHub App may read."""
    return [RepositoryOut.from_dto(item) for item in await handler.handle(ListRepositoriesQuery())]


@router.get(
    "/branches",
    dependencies=_user,
    summary="List branches of a repository",
    responses=errors({400: "The installation is not connected or suspended", 502: "GitHub did not answer"}),
)
async def branches(
    installation_id: int, repository: Repository, handler: providers.ListBranches
) -> list[str]:
    """The names, 1000 at most."""
    return await handler.handle(ListBranchesQuery(InstallationID(installation_id), repository))


@router.get(
    "/commits",
    dependencies=_user,
    summary="List commits of a branch",
    responses=errors({400: "The installation is not connected or suspended", 502: "GitHub did not answer"}),
)
async def commits(
    installation_id: int, repository: Repository, branch: str, handler: providers.ListCommits
) -> list[CommitOut]:
    """The newest 30, with the first line of each message."""
    query = ListCommitsQuery(InstallationID(installation_id), repository, branch)
    return [CommitOut.from_dto(item) for item in await handler.handle(query)]


async def _read(handler: ReadBlueprintQueryHandler, ref: RepositoryRef) -> Blueprint:
    installation = None if ref.installation_id is None else InstallationID(ref.installation_id)
    query = ReadBlueprintQuery(installation, ref.repository, ref.branch)
    return Blueprint.parse(await handler.handle(query), ref)


@router.get(
    "/blueprint",
    dependencies=_user,
    summary="Read the autodeploy.yaml of a repository",
    responses=errors(
        {400: "The file is not valid", 404: "The branch has no autodeploy.yaml", 502: "GitHub did not answer"}
    ),
)
async def blueprint(ref: Annotated[RepositoryRef, Query()], handler: providers.ReadBlueprint) -> BlueprintOut:
    """What it describes, and in `secrets` which values it needs. Changes nothing."""
    return BlueprintOut.from_blueprint(await _read(handler, ref))


@router.post(
    "/projects",
    status_code=201,
    dependencies=_admin,
    summary="Create a project from its autodeploy.yaml",
    responses=errors(
        {
            400: "The file is not valid, or a secret has no value",
            404: "The branch has no autodeploy.yaml",
            409: "A name is taken, or a service is not installed",
            502: "GitHub did not answer",
        }
    ),
)
async def create_project(
    body: ProjectFromBlueprint,
    user: CurrentUser,
    reader: providers.ReadBlueprint,
    handler: providers.CreateFromBlueprint,
) -> CreatedProject:
    """Creates and deploys everything that the file describes, or nothing. Administrators only."""
    command = CreateFromBlueprintCommand(
        name=body.name,
        description=body.description,
        content=body.to_content(await _read(reader, body), is_admin=user.role == Role.ADMIN),
        created_by=user.email,
    )
    return CreatedProject(id=(await handler.handle(command)).value)


@router.get(
    "/environments/{environment_id}/blueprint",
    dependencies=_user,
    summary="Compare an autodeploy.yaml with an environment",
    responses=errors(
        {
            400: "The file is not valid",
            404: "The environment or the file does not exist",
            502: "GitHub did not answer",
        }
    ),
)
async def environment_blueprint(
    environment_id: UUID,
    ref: Annotated[RepositoryRef, Query()],
    reader: providers.ReadBlueprint,
    handler: providers.GetEnvironmentContent,
) -> BlueprintOut:
    """As reading the file, but `secrets` has only those without a value, and `unmentioned` what the file
    does not list."""
    stored = await handler.handle(GetEnvironmentContentQuery(EnvironmentID(environment_id)))
    return BlueprintOut.from_blueprint(await _read(reader, ref), stored)


@router.post(
    "/environments/{environment_id}/blueprint",
    status_code=202,
    summary="Apply an autodeploy.yaml to an environment",
    responses=errors(
        {
            400: "The file is not valid, or a secret has no value",
            404: "The environment or the file does not exist",
            409: "It is a preview, or something in it is being deleted",
            502: "GitHub did not answer",
        }
    ),
)
async def apply_blueprint(
    environment_id: UUID,
    body: BlueprintIn,
    user: CurrentUser,
    reader: providers.ReadBlueprint,
    content: providers.GetEnvironmentContent,
    handler: providers.ApplyBlueprint,
) -> None:
    """Sets everything in it up as the file says now, and deploys all its applications. Deletes nothing."""
    id = EnvironmentID(environment_id)
    stored = await content.handle(GetEnvironmentContentQuery(id))
    command = ApplyBlueprintCommand(
        environment_id=id,
        content=body.to_content(await _read(reader, body), stored, is_admin=user.role == Role.ADMIN),
        created_by=user.email,
    )
    await handler.handle(command)


@router.get("/environments/{environment_id}/export", dependencies=_user, summary="Export an environment")
async def export_environment(
    environment_id: UUID,
    handler: providers.ExportEnvironment,
    format: Literal["autodeploy", "compose"] = "autodeploy",
) -> Response:
    """As autodeploy.yaml or docker-compose.yml. Secrets are named, without their values."""
    content = await handler.handle(ExportEnvironmentQuery(EnvironmentID(environment_id)))
    if format == "compose":
        return download(compose.export_compose(content), "docker-compose.yml")
    return download(compose.export_blueprint(content, get_providers()), "autodeploy.yaml")


@router.post(
    "/convert/compose",
    dependencies=_user,
    summary="Convert a docker-compose.yml",
    responses=errors({400: "The file is not valid"}),
)
def convert_compose(body: ImportIn) -> ComposeImport:
    """Into an autodeploy.yaml. Saves nothing: put the file into the repository."""
    return compose.import_compose(body.content, get_providers())


@router.post(
    "/webhook",
    status_code=202,
    summary="Receive a webhook",
    responses=errors(
        {400: "The delivery id is missing, or the body is too large", 401: "The signature is wrong"}
    ),
)
async def webhook(
    request: Request,
    handler: providers.ReceiveWebhook,
    x_github_event: Annotated[str, Header(max_length=64)] = "",
    x_github_delivery: Annotated[str, Header(max_length=64)] = "",
    x_hub_signature_256: Annotated[str, Header(max_length=100)] = "",
) -> dict[str, bool]:
    """For GitHub only, authenticated by the signature over the raw body."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise InvalidWebhook("Payload too large")
    command = ReceiveWebhookCommand(
        delivery_id=x_github_delivery,
        event=x_github_event,
        signature=x_hub_signature_256,
        body=bytes(body),
    )
    return {"accepted": await handler.handle(command)}


@catalog_router.get("", dependencies=_user, summary="List the catalog")
def list_catalog() -> list[catalog.CatalogEntry]:
    """Ready applications, from their official images."""
    return catalog.list_entries()


@catalog_router.post(
    "/{entry}",
    status_code=202,
    dependencies=_admin,
    summary="Install from the catalog into a new project",
    responses=errors(
        {404: "The catalog has no such application", 409: "The name is taken, or a service is not installed"}
    ),
)
async def install_in_new_project(
    entry: str, body: catalog.InstallIn, user: CurrentUser, handler: providers.CreateFromBlueprint
) -> catalog.Installed:
    """Creates and deploys it, in a project with the same name. The answer is the only one that has its
    passwords. Administrators only."""
    content, passwords, login = catalog.prepare(entry, body.name)
    project = await handler.handle(CreateFromBlueprintCommand(body.name, "", content, user.email))
    return catalog.Installed(project_id=project.value, login=login, secrets=passwords)


@catalog_router.post(
    "/{entry}/environments/{environment_id}",
    status_code=202,
    summary="Install from the catalog into an environment",
    responses=errors(
        {
            404: "The catalog has no such application, or the environment does not exist",
            409: "The name is taken, or a service is not installed",
        }
    ),
)
async def install(
    entry: str,
    environment_id: UUID,
    body: catalog.InstallIn,
    user: CurrentUser,
    handler: providers.ApplyBlueprint,
) -> catalog.Installed:
    """Creates and deploys it. The answer is the only one that has its passwords."""
    content, passwords, login = catalog.prepare(entry, body.name)
    command = ApplyBlueprintCommand(EnvironmentID(environment_id), content, user.email, only_new=True)
    project = await handler.handle(command)
    return catalog.Installed(project_id=project.value, login=login, secrets=passwords)
