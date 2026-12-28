from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends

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

router = APIRouter(dependencies=[Depends(current_user)])
# Dashboards and alert rules belong to a project by its name, so only administrators choose names.
_admin = [Depends(require_admin)]


def _project(project: ProjectResultDTO, access: Access) -> ProjectOut:
    can_edit = access.levels is None or access.levels[project.id] is Level.EDITOR
    return ProjectOut.from_dto(project).model_copy(update={"can_edit": can_edit})


@router.get("/projects", tags=["projects"])
async def list_projects(handler: providers.ListProjects, access: CurrentAccess) -> list[ProjectOut]:
    found = await handler.handle(ListProjectsQuery())
    return [_project(item, access) for item in found if access.sees(item.id)]


@router.post("/projects", tags=["projects"], status_code=201, dependencies=_admin)
async def create_project(body: ProjectIn, handler: providers.CreateProject) -> ProjectOut:
    return ProjectOut.from_dto(await handler.handle(body.to_create()))


@router.get("/projects/{project_id}", tags=["projects"])
async def get_project(project_id: UUID, handler: providers.GetProject, access: CurrentAccess) -> ProjectOut:
    return _project(await handler.handle(GetProjectQuery(ProjectID(project_id))), access)


@router.put("/projects/{project_id}", tags=["projects"], status_code=204, dependencies=_admin)
async def update_project(project_id: UUID, body: ProjectIn, handler: providers.UpdateProject) -> None:
    await handler.handle(body.to_update(project_id))


@router.delete("/projects/{project_id}", tags=["projects"], status_code=204, dependencies=_admin)
async def delete_project(project_id: UUID, handler: providers.DeleteProject) -> None:
    await handler.handle(DeleteProjectCommand(ProjectID(project_id)))


@router.get("/projects/{project_id}/members", tags=["members"], dependencies=_admin)
async def list_members(project_id: UUID, handler: providers.ListMembers) -> list[MemberOut]:
    """Administrators are not listed: they see every project."""
    return [
        MemberOut.from_dto(item) for item in await handler.handle(ListMembersQuery(ProjectID(project_id)))
    ]


@router.put(
    "/projects/{project_id}/members/{user_id}", tags=["members"], status_code=204, dependencies=_admin
)
async def set_member(project_id: UUID, user_id: UUID, body: MemberIn, handler: providers.SetMember) -> None:
    await handler.handle(SetMemberCommand(ProjectID(project_id), user_id, body.level))


@router.delete(
    "/projects/{project_id}/members/{user_id}", tags=["members"], status_code=204, dependencies=_admin
)
async def remove_member(project_id: UUID, user_id: UUID, handler: providers.RemoveMember) -> None:
    await handler.handle(RemoveMemberCommand(ProjectID(project_id), user_id))


@router.post("/projects/{project_id}/environments", tags=["environments"], status_code=201)
async def create_environment(
    project_id: UUID, body: EnvironmentIn, handler: providers.CreateEnvironment
) -> EnvironmentOut:
    return EnvironmentOut.from_dto(await handler.handle(body.to_dto(project_id)))


@router.patch("/environments/{environment_id}", tags=["environments"], status_code=204)
async def update_environment(
    environment_id: UUID, body: EnvironmentUpdate, handler: providers.SetPreviews
) -> None:
    await handler.handle(body.to_dto(environment_id))


@router.delete("/environments/{environment_id}", tags=["environments"], status_code=204)
async def delete_environment(environment_id: UUID, handler: providers.DeleteEnvironment) -> None:
    await handler.handle(DeleteEnvironmentCommand(EnvironmentID(environment_id)))


@router.post("/environments/{environment_id}/applications", tags=["applications"], status_code=201)
async def create_application(
    environment_id: UUID, body: AppCreate, handler: providers.CreateApplication
) -> AppOut:
    return AppOut.from_dto(await handler.handle(body.to_dto(environment_id)))


@router.get("/applications/{application_id}", tags=["applications"])
async def get_application(application_id: UUID, handler: providers.GetApplication) -> AppOut:
    return AppOut.from_dto(await handler.handle(GetApplicationQuery(ApplicationID(application_id))))


@router.patch("/applications/{application_id}", tags=["applications"])
async def update_application(
    application_id: UUID, body: dict[str, Any], handler: providers.UpdateApplication
) -> AppOut:
    """Any subset of the application's settings. They apply on the next deployment."""
    return AppOut.from_dto(await handler.handle(AppChanges.parse(body).to_dto(application_id)))


@router.delete("/applications/{application_id}", tags=["applications"], status_code=202)
async def delete_application(
    application_id: UUID, handler: providers.DeleteApplication, delete_volumes: bool = False
) -> None:
    await handler.handle(DeleteApplicationCommand(ApplicationID(application_id), delete_volumes))


@router.post("/applications/{application_id}/actions/{action}", tags=["applications"], status_code=202)
async def control(
    application_id: UUID,
    action: Literal["start", "stop", "restart"],
    handler: providers.ControlApplication,
) -> None:
    await handler.handle(ControlApplicationCommand(ApplicationID(application_id), ControlAction(action)))


@router.get("/applications/{application_id}/logs", tags=["applications"])
async def container_logs(
    application_id: UUID, handler: providers.GetContainerLogs, tail: int = 200
) -> list[str]:
    return await handler.handle(GetContainerLogsQuery(ApplicationID(application_id), tail))


@router.get("/applications/{application_id}/variables", tags=["variables"])
async def list_variables(application_id: UUID, handler: providers.ListVariables) -> list[VariableOut]:
    rows = await handler.handle(ListVariablesQuery(ApplicationID(application_id)))
    return [VariableOut.from_dto(row) for row in rows]


@router.put("/applications/{application_id}/variables", tags=["variables"], status_code=204)
async def replace_variables(
    application_id: UUID, body: list[VariableIn], handler: providers.ReplaceVariables
) -> None:
    await handler.handle(to_replace_variables(application_id, body))


@router.post("/applications/{application_id}/variables/import", tags=["variables"])
async def import_variables(
    application_id: UUID, body: VariableImport, handler: providers.ImportVariables
) -> dict[str, int]:
    return {"imported": await handler.handle(body.to_dto(application_id))}
