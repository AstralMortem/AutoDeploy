from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from autodeploy.core.db import Db, get_or_404
from autodeploy.core.errors import AppError, NotFoundError, UpstreamError
from autodeploy.core.jobs import enqueue, run_and_wait
from autodeploy.identity.auth import current_user
from autodeploy.projects import service
from autodeploy.projects.models import Environment, Project
from autodeploy.projects.schemas import (
    AppCreate,
    AppOut,
    EnvironmentIn,
    EnvironmentOut,
    EnvironmentUpdate,
    ProjectIn,
    ProjectOut,
    VariableImport,
    VariableIn,
    VariableOut,
)

router = APIRouter(dependencies=[Depends(current_user)])

_WITH_APPS = selectinload(Project.environments).selectinload(Environment.applications)


@router.get("/projects", tags=["projects"])
async def list_projects(db: Db) -> list[ProjectOut]:
    rows = await db.scalars(select(Project).options(_WITH_APPS).order_by(Project.name))
    return [ProjectOut.model_validate(row) for row in rows]


@router.post("/projects", tags=["projects"], status_code=201)
async def create_project(body: ProjectIn, db: Db) -> ProjectOut:
    return ProjectOut.model_validate(await service.create_project(db, body.name, body.description))


@router.get("/projects/{project_id}", tags=["projects"])
async def get_project(project_id: UUID, db: Db) -> ProjectOut:
    row = await db.scalar(select(Project).options(_WITH_APPS).where(Project.id == project_id))
    if row is None:
        raise NotFoundError("Project not found")
    return ProjectOut.model_validate(row)


@router.put("/projects/{project_id}", tags=["projects"], status_code=204)
async def update_project(project_id: UUID, body: ProjectIn, db: Db) -> None:
    project = await get_or_404(db, Project, project_id)
    project.name, project.description = body.name, body.description


@router.delete("/projects/{project_id}", tags=["projects"], status_code=204)
async def delete_project(project_id: UUID, db: Db) -> None:
    await service.delete_project(db, await get_or_404(db, Project, project_id))


@router.post("/projects/{project_id}/environments", tags=["environments"], status_code=201)
async def create_environment(project_id: UUID, body: EnvironmentIn, db: Db) -> EnvironmentOut:
    project = await get_or_404(db, Project, project_id)
    return EnvironmentOut.model_validate(await service.create_environment(db, project, body.name))


@router.patch("/environments/{environment_id}", tags=["environments"], status_code=204)
async def update_environment(environment_id: UUID, body: EnvironmentUpdate, db: Db) -> None:
    environment = await get_or_404(db, Environment, environment_id)
    await service.update_environment(db, environment, body.previews_enabled)


@router.delete("/environments/{environment_id}", tags=["environments"], status_code=204)
async def delete_environment(environment_id: UUID, db: Db) -> None:
    await service.delete_environment(db, await get_or_404(db, Environment, environment_id))


@router.post("/environments/{environment_id}/applications", tags=["applications"], status_code=201)
async def create_application(environment_id: UUID, body: AppCreate, db: Db) -> AppOut:
    environment = await get_or_404(db, Environment, environment_id)
    return AppOut.model_validate(await service.create_application(db, environment, body))


@router.get("/applications/{application_id}", tags=["applications"])
async def get_application(application_id: UUID, db: Db) -> AppOut:
    return AppOut.model_validate(await service.get_application(db, application_id))


@router.patch("/applications/{application_id}", tags=["applications"])
async def update_application(application_id: UUID, body: dict[str, Any], db: Db) -> AppOut:
    """Any subset of the application's settings. They apply on the next deployment."""
    application = await service.get_application(db, application_id)
    try:
        service.update_application(application, body)
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, e['loc']))}: {e['msg'].removeprefix('Value error, ')}".lstrip(": ")
            for e in error.errors()
        ]
        raise AppError("; ".join(problems)) from None
    return AppOut.model_validate(application)


@router.delete("/applications/{application_id}", tags=["applications"], status_code=202)
async def delete_application(application_id: UUID, db: Db, delete_volumes: bool = False) -> None:
    await service.delete_application(db, await service.get_application(db, application_id), delete_volumes)


@router.post("/applications/{application_id}/actions/{action}", tags=["applications"], status_code=202)
async def control(application_id: UUID, action: Literal["start", "stop", "restart"], db: Db) -> None:
    application = await service.get_application(db, application_id)
    application.stopped = action == "stop"
    payload = {"application_id": str(application.id), "action": action}
    await enqueue(db, "application.control", payload, key=f"app:{application.id}")


@router.get("/applications/{application_id}/logs", tags=["applications"])
async def container_logs(application_id: UUID, db: Db, tail: int = 200) -> list[str]:
    await service.get_application(db, application_id)
    payload = {"application_id": str(application_id), "tail": min(max(tail, 1), 2000)}
    try:
        result = await run_and_wait("application.logs", payload)
    except TimeoutError, RuntimeError:
        raise UpstreamError("The worker did not return logs. Is it running?") from None
    lines: list[str] = result["lines"]
    return lines


@router.get("/applications/{application_id}/variables", tags=["variables"])
async def list_variables(application_id: UUID, db: Db) -> list[VariableOut]:
    await service.get_application(db, application_id)
    return await service.list_variables(db, application_id)


@router.put("/applications/{application_id}/variables", tags=["variables"], status_code=204)
async def replace_variables(application_id: UUID, body: list[VariableIn], db: Db) -> None:
    await service.get_application(db, application_id)
    await service.replace_variables(db, application_id, body)


@router.post("/applications/{application_id}/variables/import", tags=["variables"])
async def import_variables(application_id: UUID, body: VariableImport, db: Db) -> dict[str, int]:
    await service.get_application(db, application_id)
    return {"imported": await service.import_variables(db, application_id, body.text, body.is_secret)}
