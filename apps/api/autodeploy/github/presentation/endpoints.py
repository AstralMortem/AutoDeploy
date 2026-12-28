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
from autodeploy.shared.presentation.http.schemas import Repository, download

router = APIRouter(prefix="/github", tags=["github"])
catalog_router = APIRouter(prefix="/catalog", tags=["catalog"])
_user = [Depends(current_user)]
_admin = [Depends(require_admin)]

MAX_BODY = 25 * 1024**2  # GitHub's own limit


@router.get("", dependencies=_user)
async def status(handler: providers.GetStatus) -> GitHubStatus:
    return GitHubStatus.from_dto(await handler.handle(GetGitHubStatusQuery()))


@router.post("/manifest", dependencies=_admin)
async def manifest(handler: providers.StartManifest, organization: str | None = None) -> Manifest:
    return Manifest.from_dto(await handler.handle(StartManifestCommand(organization)))


@router.post("/app", status_code=204, dependencies=_admin)
async def finish(body: CodeIn, handler: providers.FinishManifest) -> None:
    await handler.handle(body.to_dto())


@router.delete("/app", status_code=204, dependencies=_admin)
async def disconnect(handler: providers.Disconnect) -> None:
    await handler.handle(DisconnectCommand())


@router.post("/sync", status_code=204, dependencies=_user)
async def sync(handler: providers.SyncInstallations) -> None:
    await handler.handle(SyncInstallationsCommand())


@router.get("/repositories", dependencies=_user)
async def repositories(handler: providers.ListRepositories) -> list[RepositoryOut]:
    return [RepositoryOut.from_dto(item) for item in await handler.handle(ListRepositoriesQuery())]


@router.get("/branches", dependencies=_user)
async def branches(
    installation_id: int, repository: Repository, handler: providers.ListBranches
) -> list[str]:
    return await handler.handle(ListBranchesQuery(InstallationID(installation_id), repository))


@router.get("/commits", dependencies=_user)
async def commits(
    installation_id: int, repository: Repository, branch: str, handler: providers.ListCommits
) -> list[CommitOut]:
    query = ListCommitsQuery(InstallationID(installation_id), repository, branch)
    return [CommitOut.from_dto(item) for item in await handler.handle(query)]


async def _read(handler: ReadBlueprintQueryHandler, ref: RepositoryRef) -> Blueprint:
    query = ReadBlueprintQuery(InstallationID(ref.installation_id), ref.repository, ref.branch)
    return Blueprint.parse(await handler.handle(query), ref)


@router.get("/blueprint", dependencies=_user)
async def blueprint(ref: Annotated[RepositoryRef, Query()], handler: providers.ReadBlueprint) -> BlueprintOut:
    """What the autodeploy.yaml of a repository describes."""
    return BlueprintOut.from_blueprint(await _read(handler, ref))


@router.post("/projects", status_code=201, dependencies=_admin)
async def create_project(
    body: ProjectFromBlueprint,
    user: CurrentUser,
    reader: providers.ReadBlueprint,
    handler: providers.CreateFromBlueprint,
) -> CreatedProject:
    """Create and deploy everything the autodeploy.yaml of a repository describes."""
    command = CreateFromBlueprintCommand(
        name=body.name,
        description=body.description,
        content=body.to_content(await _read(reader, body), is_admin=user.role == Role.ADMIN),
        created_by=user.email,
    )
    return CreatedProject(id=(await handler.handle(command)).value)


@router.get("/environments/{environment_id}/blueprint", dependencies=_user)
async def environment_blueprint(
    environment_id: UUID,
    ref: Annotated[RepositoryRef, Query()],
    reader: providers.ReadBlueprint,
    handler: providers.GetEnvironmentContent,
) -> BlueprintOut:
    """The same, compared with what the environment has."""
    stored = await handler.handle(GetEnvironmentContentQuery(EnvironmentID(environment_id)))
    return BlueprintOut.from_blueprint(await _read(reader, ref), stored)


@router.post("/environments/{environment_id}/blueprint", status_code=202)
async def apply_blueprint(
    environment_id: UUID,
    body: BlueprintIn,
    user: CurrentUser,
    reader: providers.ReadBlueprint,
    content: providers.GetEnvironmentContent,
    handler: providers.ApplyBlueprint,
) -> None:
    """Set the environment up as the autodeploy.yaml says now, and deploy all applications in it."""
    id = EnvironmentID(environment_id)
    stored = await content.handle(GetEnvironmentContentQuery(id))
    command = ApplyBlueprintCommand(
        environment_id=id,
        content=body.to_content(await _read(reader, body), stored, is_admin=user.role == Role.ADMIN),
        created_by=user.email,
    )
    await handler.handle(command)


@router.get("/environments/{environment_id}/export", dependencies=_user)
async def export_environment(
    environment_id: UUID,
    handler: providers.ExportEnvironment,
    format: Literal["autodeploy", "compose"] = "autodeploy",
) -> Response:
    """The environment as autodeploy.yaml or docker-compose.yml. Secrets are named, without their values."""
    content = await handler.handle(ExportEnvironmentQuery(EnvironmentID(environment_id)))
    if format == "compose":
        return download(compose.export_compose(content), "docker-compose.yml")
    return download(compose.export_blueprint(content, get_providers()), "autodeploy.yaml")


@router.post("/convert/compose", dependencies=_user)
def convert_compose(body: ImportIn) -> ComposeImport:
    """A docker-compose.yml as autodeploy.yaml. Saves nothing: put the file into the repository."""
    return compose.import_compose(body.content, get_providers())


@router.post("/webhook", status_code=202)
async def webhook(
    request: Request,
    handler: providers.ReceiveWebhook,
    x_github_event: Annotated[str, Header(max_length=64)] = "",
    x_github_delivery: Annotated[str, Header(max_length=64)] = "",
    x_hub_signature_256: Annotated[str, Header(max_length=100)] = "",
) -> dict[str, bool]:
    """Called by GitHub, authenticated by the signature over the raw body."""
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


@catalog_router.get("", dependencies=_user)
def list_catalog() -> list[catalog.CatalogEntry]:
    """Ready applications, from their official images."""
    return catalog.list_entries()


@catalog_router.post("/{entry}", status_code=202, dependencies=_admin)
async def install_in_new_project(
    entry: str, body: catalog.InstallIn, user: CurrentUser, handler: providers.CreateFromBlueprint
) -> catalog.Installed:
    """Create and deploy one, in a project of its own with the same name."""
    content, passwords, login = catalog.prepare(entry, body.name)
    project = await handler.handle(CreateFromBlueprintCommand(body.name, "", content, user.email))
    return catalog.Installed(project_id=project.value, login=login, secrets=passwords)


@catalog_router.post("/{entry}/environments/{environment_id}", status_code=202)
async def install(
    entry: str,
    environment_id: UUID,
    body: catalog.InstallIn,
    user: CurrentUser,
    handler: providers.ApplyBlueprint,
) -> catalog.Installed:
    """Create and deploy one in an environment."""
    content, passwords, login = catalog.prepare(entry, body.name)
    command = ApplyBlueprintCommand(EnvironmentID(environment_id), content, user.email, only_new=True)
    project = await handler.handle(command)
    return catalog.Installed(project_id=project.value, login=login, secrets=passwords)
