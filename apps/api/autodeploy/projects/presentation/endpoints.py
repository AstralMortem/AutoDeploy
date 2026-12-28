from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from autodeploy.identity.core.domain.access import Access, Level
from autodeploy.identity.presentation.security import CurrentAccess, current_user, require_admin
from autodeploy.projects.core.application.commands import (
    ControlApplicationCommand,
    DeleteApplicationCommand,
    DeleteEnvironmentCommand,
    DeleteProjectCommand,
    RemoveMemberCommand,
    SetMemberCommand,
)
from autodeploy.projects.core.application.queries import (
    GetApplicationQuery,
    GetContainerLogsQuery,
    GetProjectQuery,
    ListMembersQuery,
    ListProjectsQuery,
    ListVariablesQuery,
    ProjectResultDTO,
)
from autodeploy.projects.core.domain.enums import ControlAction
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID, ProjectID
from autodeploy.projects.presentation import providers
from autodeploy.projects.presentation.schemas import (
    AppChanges,
    AppCreate,
    AppOut,
    EnvironmentIn,
    EnvironmentOut,
    EnvironmentUpdate,
    MemberIn,
    MemberOut,
    ProjectIn,
    ProjectOut,
    VariableImport,
    VariableIn,
    VariableOut,
    to_replace_variables,
)
from autodeploy.shared.presentation.http.openapi import errors

router = APIRouter(dependencies=[Depends(current_user)])
# Dashboards and alert rules belong to a project by its name, so only administrators choose names.
_admin = [Depends(require_admin)]


def _project(project: ProjectResultDTO, access: Access) -> ProjectOut:
    can_edit = access.levels is None or access.levels[project.id] is Level.EDITOR
    return ProjectOut.from_dto(project).model_copy(update={"can_edit": can_edit})


@router.get("/projects", tags=["projects"], summary="List projects")
async def list_projects(handler: providers.ListProjects, access: CurrentAccess) -> list[ProjectOut]:
    """With their environments and applications. This is where to find ids. Members see only their own
    projects."""
    found = await handler.handle(ListProjectsQuery())
    return [_project(item, access) for item in found if access.sees(item.id)]


@router.post(
    "/projects",
    tags=["projects"],
    status_code=201,
    dependencies=_admin,
    summary="Create a project",
    responses=errors({409: "The name is taken"}),
)
async def create_project(body: ProjectIn, handler: providers.CreateProject) -> ProjectOut:
    """It starts with an environment named production. Administrators only."""
    return ProjectOut.from_dto(await handler.handle(body.to_create()))


@router.get("/projects/{project_id}", tags=["projects"], summary="Get a project")
async def get_project(project_id: UUID, handler: providers.GetProject, access: CurrentAccess) -> ProjectOut:
    """With its environments and applications."""
    return _project(await handler.handle(GetProjectQuery(ProjectID(project_id))), access)


@router.put(
    "/projects/{project_id}",
    tags=["projects"],
    status_code=204,
    dependencies=_admin,
    summary="Rename or describe a project",
    responses=errors({409: "The name is taken"}),
)
async def update_project(project_id: UUID, body: ProjectIn, handler: providers.UpdateProject) -> None:
    """Dashboards and alert rules belong to a project by its name, so they have to be renamed too.
    Administrators only."""
    await handler.handle(body.to_update(project_id))


@router.delete(
    "/projects/{project_id}",
    tags=["projects"],
    status_code=204,
    dependencies=_admin,
    summary="Delete a project",
    responses=errors({409: "It still has applications or resources"}),
)
async def delete_project(project_id: UUID, handler: providers.DeleteProject) -> None:
    """Its applications and resources have to be deleted first. Administrators only."""
    await handler.handle(DeleteProjectCommand(ProjectID(project_id)))


@router.get(
    "/projects/{project_id}/members",
    tags=["members"],
    dependencies=_admin,
    summary="List the members of a project",
    responses=errors({403: "Administrators only."}),
)
async def list_members(project_id: UUID, handler: providers.ListMembers) -> list[MemberOut]:
    """Administrators are not listed: they see every project. Administrators only."""
    return [
        MemberOut.from_dto(item) for item in await handler.handle(ListMembersQuery(ProjectID(project_id)))
    ]


@router.put(
    "/projects/{project_id}/members/{user_id}",
    tags=["members"],
    status_code=204,
    dependencies=_admin,
    summary="Add a member, or change the access",
)
async def set_member(project_id: UUID, user_id: UUID, body: MemberIn, handler: providers.SetMember) -> None:
    """Administrators only."""
    await handler.handle(SetMemberCommand(ProjectID(project_id), user_id, body.level))


@router.delete(
    "/projects/{project_id}/members/{user_id}",
    tags=["members"],
    status_code=204,
    dependencies=_admin,
    summary="Remove a member from a project",
)
async def remove_member(project_id: UUID, user_id: UUID, handler: providers.RemoveMember) -> None:
    """Administrators only."""
    await handler.handle(RemoveMemberCommand(ProjectID(project_id), user_id))


@router.post(
    "/projects/{project_id}/environments",
    tags=["environments"],
    status_code=201,
    summary="Create an environment",
    responses=errors({409: "The name is taken"}),
)
async def create_environment(
    project_id: UUID, body: EnvironmentIn, handler: providers.CreateEnvironment
) -> EnvironmentOut:
    """It has a network of its own: applications in other environments are not reachable."""
    return EnvironmentOut.from_dto(await handler.handle(body.to_dto(project_id)))


@router.patch(
    "/environments/{environment_id}",
    tags=["environments"],
    status_code=204,
    summary="Turn pull request previews on or off",
    responses=errors({409: "It is a preview itself, or another environment is copied already"}),
)
async def update_environment(
    environment_id: UUID, body: EnvironmentUpdate, handler: providers.SetPreviews
) -> None:
    """Each pull request then gets a copy of this environment, with its variables and with empty databases."""
    await handler.handle(body.to_dto(environment_id))


@router.delete(
    "/environments/{environment_id}",
    tags=["environments"],
    status_code=204,
    summary="Delete an environment",
    responses=errors({409: "It still has applications, resources or previews"}),
)
async def delete_environment(environment_id: UUID, handler: providers.DeleteEnvironment) -> None:
    """A preview goes with everything in it. In others the applications and resources have to be deleted
    first."""
    await handler.handle(DeleteEnvironmentCommand(EnvironmentID(environment_id)))


@router.post(
    "/environments/{environment_id}/applications",
    tags=["applications"],
    status_code=201,
    summary="Create an application",
    responses=errors({409: "The name is taken"}),
)
async def create_application(
    environment_id: UUID, body: AppCreate, handler: providers.CreateApplication
) -> AppOut:
    """Does not deploy it. Which fields are needed depends on `source`: `image`; `installation_id`,
    `repository` and `branch`; or `git_url` and `branch`."""
    return AppOut.from_dto(await handler.handle(body.to_dto(environment_id)))


@router.get("/applications/{application_id}", tags=["applications"], summary="Get an application")
async def get_application(application_id: UUID, handler: providers.GetApplication) -> AppOut:
    """All its settings and the state of its container."""
    return AppOut.from_dto(await handler.handle(GetApplicationQuery(ApplicationID(application_id))))


@router.patch(
    "/applications/{application_id}",
    tags=["applications"],
    summary="Change settings of an application",
    responses=errors({400: "A value is not valid, or does not fit the others"}),
)
async def update_application(
    application_id: UUID, body: dict[str, Any], handler: providers.UpdateApplication
) -> AppOut:
    """Any subset of the fields for creating one, except the name. They apply on the next deployment;
    `jobs` apply at once. Unknown fields are ignored."""
    return AppOut.from_dto(await handler.handle(AppChanges.parse(body).to_dto(application_id)))


@router.delete(
    "/applications/{application_id}", tags=["applications"], status_code=202, summary="Delete an application"
)
async def delete_application(
    application_id: UUID,
    handler: providers.DeleteApplication,
    delete_volumes: Annotated[
        bool, Query(description="Also delete the files in its volumes. This cannot be undone")
    ] = False,
) -> None:
    """In the background, with its containers, variables and deployments. Volumes are kept unless
    `delete_volumes` is true."""
    await handler.handle(DeleteApplicationCommand(ApplicationID(application_id), delete_volumes))


@router.post(
    "/applications/{application_id}/actions/{action}",
    tags=["applications"],
    status_code=202,
    summary="Start, stop or restart an application",
)
async def control(
    application_id: UUID,
    action: Literal["start", "stop", "restart"],
    handler: providers.ControlApplication,
) -> None:
    """In the background. A stopped application stays stopped until it is started or deployed."""
    await handler.handle(ControlApplicationCommand(ApplicationID(application_id), ControlAction(action)))


@router.get(
    "/applications/{application_id}/logs",
    tags=["applications"],
    summary="Read the newest container output",
    responses=errors({502: "The worker did not answer"}),
)
async def container_logs(
    application_id: UUID,
    handler: providers.GetContainerLogs,
    tail: Annotated[int, Query(description="Number of lines, at most 2000")] = 200,
) -> list[str]:
    """Of the container that runs now, oldest line first. For history and search use telemetry/logs."""
    return await handler.handle(GetContainerLogsQuery(ApplicationID(application_id), tail))


@router.get("/applications/{application_id}/variables", tags=["variables"], summary="List variables")
async def list_variables(application_id: UUID, handler: providers.ListVariables) -> list[VariableOut]:
    """The value of a secret is always null. Variables from linked resources are not listed: see links."""
    rows = await handler.handle(ListVariablesQuery(ApplicationID(application_id)))
    return [VariableOut.from_dto(row) for row in rows]


@router.put(
    "/applications/{application_id}/variables",
    tags=["variables"],
    status_code=204,
    summary="Replace all variables",
    responses=errors({400: "A name is there twice, or a new variable has no value"}),
)
async def replace_variables(
    application_id: UUID, body: list[VariableIn], handler: providers.ReplaceVariables
) -> None:
    """Variables that are not in the list are deleted. A `value` of null keeps the stored one. Applies on
    the next deployment."""
    await handler.handle(to_replace_variables(application_id, body))


@router.post(
    "/applications/{application_id}/variables/import",
    tags=["variables"],
    summary="Import a .env file",
    responses=errors({400: "A line is not NAME=value"}),
)
async def import_variables(
    application_id: UUID, body: VariableImport, handler: providers.ImportVariables
) -> dict[str, int]:
    """Adds and overwrites; other variables stay. Answers with how many were read. Applies on the next
    deployment."""
    return {"imported": await handler.handle(body.to_dto(application_id))}
