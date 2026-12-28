from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from autodeploy.projects.presentation.schemas import EnvironmentRef
from autodeploy.shared.presentation.http.schemas import GitRef, Response


class DeploymentApp(Response):
    id: UUID
    name: str
    environment: EnvironmentRef


class DeploymentOut(Response):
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


class LogLineOut(Response):
    position: int
    stage: str
    line: str
    created_at: datetime


class DeploymentLog(Response):
    status: str
    in_progress: bool
    error: str | None
    lines: list[LogLineOut]


class DeployIn(BaseModel):
    # A branch, tag or full commit id; empty deploys the configured branch.
    ref: GitRef | None = None
