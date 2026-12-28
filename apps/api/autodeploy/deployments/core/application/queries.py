from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autodeploy.deployments.core.domain.entities import Deployment, JobRun, LogLine
from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.projects.core.application.queries import EnvironmentRefDTO
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.queries import Query, QueryResultDTO


@dataclass(slots=True, frozen=True)
class ListDeploymentsQuery(Query):
    application_id: ApplicationID | None
    before: DeploymentID | None
    limit: int
    projects: frozenset[UUID] | None = None  # None: of all


@dataclass(slots=True, frozen=True)
class GetDeploymentQuery(Query):
    deployment_id: DeploymentID


@dataclass(slots=True, frozen=True)
class GetDeploymentProgressQuery(Query):
    deployment_id: DeploymentID
    after: int  # position of the last line already read


@dataclass(slots=True, frozen=True)
class DeploymentAppDTO(QueryResultDTO):
    id: UUID
    name: str
    environment: EnvironmentRefDTO


@dataclass(slots=True, frozen=True)
class DeploymentResultDTO(QueryResultDTO):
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
    application: DeploymentAppDTO

    @classmethod
    def from_entity(cls, deployment: Deployment) -> DeploymentResultDTO:
        application = deployment.application
        return cls(
            id=deployment.id.value,
            status=deployment.status.value,
            trigger=deployment.trigger.value,
            created_by=deployment.created_by,
            image=deployment.image,
            ref=deployment.ref,
            commit_sha=deployment.commit_sha,
            commit_message=deployment.commit_message,
            error=deployment.error,
            rollback_of=deployment.rollback_of.value if deployment.rollback_of else None,
            created_at=deployment.created_at,
            started_at=deployment.started_at,
            finished_at=deployment.finished_at,
            application=DeploymentAppDTO(
                id=application.id.value,
                name=application.name,
                environment=EnvironmentRefDTO.from_entity(application.environment),
            ),
        )


@dataclass(slots=True, frozen=True)
class LogLineDTO(QueryResultDTO):
    position: int
    stage: str
    line: str
    created_at: datetime

    @classmethod
    def from_entity(cls, line: LogLine) -> LogLineDTO:
        return cls(position=line.position, stage=line.stage.value, line=line.line, created_at=line.created_at)


@dataclass(slots=True, frozen=True)
class DeploymentProgressDTO(QueryResultDTO):
    status: str
    in_progress: bool
    error: str | None
    lines: list[LogLineDTO]


@dataclass(slots=True, frozen=True)
class ListJobsQuery(Query):
    application_id: ApplicationID


@dataclass(slots=True, frozen=True)
class ListJobRunsQuery(Query):
    application_id: ApplicationID
    name: str


@dataclass(slots=True, frozen=True)
class GetJobRunQuery(Query):
    run_id: JobRunID


@dataclass(slots=True, frozen=True)
class JobRunDTO(QueryResultDTO):
    id: UUID
    application_id: UUID
    name: str
    command: str
    created_by: str | None
    status: str
    in_progress: bool
    exit_code: int | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    output: str

    @classmethod
    def from_entity(cls, run: JobRun) -> JobRunDTO:
        return cls(
            id=run.id.value,
            application_id=run.application_id.value,
            name=run.name,
            command=run.command,
            created_by=run.created_by,
            status=run.status.value,
            in_progress=run.status.in_progress,
            exit_code=run.exit_code,
            error=run.error,
            created_at=run.created_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            output=run.output,
        )


@dataclass(slots=True, frozen=True)
class JobDTO(QueryResultDTO):
    name: str
    command: str
    schedule: str | None
    timeout_minutes: int
    next_run: datetime | None
    last_run: JobRunDTO | None
