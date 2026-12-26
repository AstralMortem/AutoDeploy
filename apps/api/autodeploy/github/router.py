import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from autodeploy.core.db import Db
from autodeploy.core.errors import AppError
from autodeploy.github import client, service
from autodeploy.github.models import GitHubApp, GitHubEvent, GitHubInstallation
from autodeploy.identity.auth import current_user, require_admin
from autodeploy.identity.settings import load
from autodeploy.projects.schemas import Repository

router = APIRouter(prefix="/github", tags=["github"])
_user = [Depends(current_user)]
_admin = [Depends(require_admin)]

MAX_BODY = 25 * 1024**2  # GitHub's own limit


class InstallationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account: str
    suspended: bool


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    delivery_id: str
    event: str
    repository: str | None
    result: str
    created_at: datetime


class GitHubStatus(BaseModel):
    connected: bool
    name: str | None = None
    html_url: str | None = None
    install_url: str | None = None
    installations: list[InstallationOut] = []
    events: list[EventOut] = []


class CodeIn(BaseModel):
    code: str = Field(max_length=200)
    state: str = Field(max_length=200)


class RepositoryOut(BaseModel):
    installation_id: int
    full_name: str
    private: bool
    default_branch: str


class CommitOut(BaseModel):
    sha: str
    message: str
    author: str
    date: datetime


@router.get("", dependencies=_user)
async def status(db: Db) -> GitHubStatus:
    app = await load(db, "github_app", GitHubApp)
    if app is None:
        return GitHubStatus(connected=False)
    installations = await db.scalars(select(GitHubInstallation).order_by(GitHubInstallation.account))
    events = await db.scalars(select(GitHubEvent).order_by(GitHubEvent.created_at.desc()).limit(20))
    return GitHubStatus(
        connected=True,
        name=app.name,
        html_url=app.html_url,
        install_url=f"{app.html_url}/installations/new",
        installations=[InstallationOut.model_validate(row) for row in installations],
        events=[EventOut.model_validate(row) for row in events],
    )


@router.post("/manifest", dependencies=_admin)
async def manifest(db: Db, organization: str | None = None) -> service.Manifest:
    return await service.start_manifest(db, organization)


@router.post("/app", status_code=204, dependencies=_admin)
async def finish(body: CodeIn, db: Db) -> None:
    await service.finish_manifest(db, body.code, body.state)


@router.delete("/app", status_code=204, dependencies=_admin)
async def disconnect(db: Db) -> None:
    await service.disconnect(db)


@router.post("/sync", status_code=204, dependencies=_user)
async def sync(db: Db) -> None:
    await service.sync_installations(db)


@router.get("/repositories", dependencies=_user)
async def repositories(db: Db) -> list[RepositoryOut]:
    installations = await db.scalars(select(GitHubInstallation.id).where(~GitHubInstallation.suspended))
    return [
        RepositoryOut(
            installation_id=installation_id,
            full_name=item["full_name"],
            private=item["private"],
            default_branch=item["default_branch"],
        )
        for installation_id in installations.all()
        for item in await client.repositories(installation_id)
    ]


@router.get("/branches", dependencies=_user)
async def branches(installation_id: int, repository: Repository, db: Db) -> list[str]:
    await service.require_installation(db, installation_id)
    return await client.branches(installation_id, repository)


@router.get("/commits", dependencies=_user)
async def commits(installation_id: int, repository: Repository, branch: str, db: Db) -> list[CommitOut]:
    await service.require_installation(db, installation_id)
    return [
        CommitOut(
            sha=item["sha"],
            message=item["commit"]["message"].splitlines()[0] if item["commit"]["message"] else "",
            author=item["commit"]["author"]["name"],
            date=item["commit"]["author"]["date"],
        )
        for item in await client.commits(installation_id, repository, branch)
    ]


@router.post("/webhook", status_code=202)
async def webhook(
    request: Request,
    db: Db,
    x_github_event: Annotated[str, Header(max_length=64)] = "",
    x_github_delivery: Annotated[str, Header(max_length=64)] = "",
    x_hub_signature_256: Annotated[str, Header(max_length=100)] = "",
) -> dict[str, bool]:
    """Called by GitHub, authenticated by the signature over the raw body."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise AppError("Payload too large")
    await service.verify_signature(db, bytes(body), x_hub_signature_256)
    if not x_github_delivery:
        raise AppError("Missing delivery id")
    accepted = await service.receive(db, x_github_delivery, x_github_event, json.loads(body))
    return {"accepted": accepted}
