import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from autodeploy.core.db import Db, session_scope
from autodeploy.core.errors import AppError
from autodeploy.deployments import service
from autodeploy.deployments.models import IN_PROGRESS, Deployment, DeploymentLog
from autodeploy.identity.auth import CurrentUser, current_user
from autodeploy.projects.schemas import EnvironmentRef, GitRef
from autodeploy.projects.service import get_application

router = APIRouter(tags=["deployments"], dependencies=[Depends(current_user)])


class DeploymentApp(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    environment: EnvironmentRef


class DeploymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    trigger: str
    created_by: str
    image: str | None
    ref: str | None
    commit_sha: str | None
    commit_message: str | None
    error: str | None
    rollback_of: UUID | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    application: DeploymentApp


class DeployIn(BaseModel):
    # A branch, tag or full commit id; empty deploys the configured branch.
    ref: GitRef | None = None


@router.get("/deployments")
async def list_deployments(
    db: Db, application_id: UUID | None = None, before: UUID | None = None, limit: int = 30
) -> list[DeploymentOut]:
    query = select(Deployment).order_by(Deployment.id.desc()).limit(min(max(limit, 1), 100))
    if application_id:
        query = query.where(Deployment.application_id == application_id)
    if before:
        query = query.where(Deployment.id < before)
    return [DeploymentOut.model_validate(row) for row in await db.scalars(query)]


@router.post("/applications/{application_id}/deployments", status_code=202)
async def deploy(
    application_id: UUID, user: CurrentUser, db: Db, body: DeployIn | None = None
) -> DeploymentOut:
    application = await get_application(db, application_id)
    commit = None
    if body and body.ref:
        if application.source == "image":
            raise AppError("This application deploys an image, which has no commits")
        commit = service.CommitInfo(ref=body.ref)
    row = await service.create_deployment(
        db, application, trigger="manual", created_by=user.email, commit=commit
    )
    return DeploymentOut.model_validate(row)


@router.get("/deployments/{deployment_id}")
async def get_deployment(deployment_id: UUID, db: Db) -> DeploymentOut:
    return DeploymentOut.model_validate(await service.get_deployment(db, deployment_id))


@router.post("/deployments/{deployment_id}/cancel", status_code=202)
async def cancel(deployment_id: UUID, db: Db) -> None:
    await service.cancel(db, await service.get_deployment(db, deployment_id))


@router.post("/deployments/{deployment_id}/rollback", status_code=202)
async def rollback(deployment_id: UUID, user: CurrentUser, db: Db) -> DeploymentOut:
    target = await service.get_deployment(db, deployment_id)
    return DeploymentOut.model_validate(await service.rollback(db, target, user.email))


@router.get("/deployments/{deployment_id}/stream")
async def stream(
    deployment_id: UUID, db: Db, last_event_id: Annotated[int, Header()] = 0
) -> StreamingResponse:
    """Server-sent events: `log` for each line and `status` on changes, until the deployment ends."""
    await service.get_deployment(db, deployment_id)
    return StreamingResponse(
        _events(deployment_id, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _events(deployment_id: UUID, position: int) -> AsyncIterator[str]:
    status = ""
    idle = 0
    while True:
        # Status first: when it is final, the lines read after it are complete.
        async with session_scope() as session:
            row = await session.get(Deployment, deployment_id)
            if row is None:
                return
            lines = (
                await session.scalars(
                    select(DeploymentLog)
                    .where(DeploymentLog.deployment_id == deployment_id, DeploymentLog.id > position)
                    .order_by(DeploymentLog.id)
                    .limit(1000)
                )
            ).all()
        for line in lines:
            position = line.id
            data = {"stage": line.stage, "line": line.line, "at": line.created_at.isoformat()}
            yield f"id: {position}\nevent: log\ndata: {json.dumps(data)}\n\n"
        if row.status != status and not (lines and row.status not in IN_PROGRESS):
            status = row.status
            yield f"event: status\ndata: {json.dumps({'status': status, 'error': row.error})}\n\n"
            if status not in IN_PROGRESS:
                return
        if not lines:
            idle += 1
            if idle % 15 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1)
