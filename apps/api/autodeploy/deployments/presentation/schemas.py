from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from autodeploy.projects.presentation.schemas import EnvironmentRef
from autodeploy.shared.presentation.http.schemas import GitRef, Response


class DeploymentApp(Response):
    id: UUID
    name: str
    environment: EnvironmentRef


class DeploymentOut(Response):
    id: UUID
    status: str = Field(
        description="queued, cloning, building, deploying, health_check, active, failed, cancelled, "
        "superseded or rolled_back",
        examples=["active"],
    )
    trigger: str = Field(
        description="What started it: manual, push, pull_request, rollback, credentials (a new "
        "password) or restore",
        examples=["push"],
    )
    created_by: str = Field(description="Email of a user, or the name of whatever started it")
    image: str | None = Field(description="Null until it is built or pulled")
    ref: str | None = Field(
        description="The branch, tag or commit that was asked for. Null for an image", examples=["main"]
    )
    commit_sha: str | None
    commit_message: str | None
    error: str | None = Field(description="Why it failed")
    rollback_of: UUID | None = Field(description="The deployment that this one brought back")
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    application: DeploymentApp


class LogLineOut(Response):
    position: int = Field(description="Counts up within the deployment")
    stage: str = Field(description="The step that wrote the line")
    line: str
    created_at: datetime


class DeploymentLog(Response):
    status: str
    in_progress: bool = Field(description="False: the deployment has ended")
    error: str | None = Field(description="Why it failed")
    lines: list[LogLineOut]


class DeployIn(BaseModel):
    ref: GitRef | None = Field(
        default=None,
        description="A branch, tag or full commit id. Null: the configured branch",
        examples=["v1.4.0"],
    )


class JobRunSummary(Response):
    id: UUID
    application_id: UUID
    name: str
    command: str
    created_by: str | None = Field(description="Email of a user. Null: the schedule")
    status: str = Field(description="queued, running, succeeded, failed or cancelled", examples=["succeeded"])
    in_progress: bool
    exit_code: int | None = Field(description="Of the command. Null while it runs, or when it never started")
    error: str | None = Field(description="Why it could not run or was stopped")
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class JobRunOut(JobRunSummary):
    output: str = Field(description="Its last lines, once it has ended")


class JobOut(Response):
    name: str
    command: str
    schedule: str | None = Field(
        description="cron with five fields, in UTC. Null: only when somebody starts it",
        examples=["0 3 * * *"],
    )
    timeout_minutes: int
    next_run: datetime | None = Field(description="Null without a schedule")
    last_run: JobRunSummary | None
