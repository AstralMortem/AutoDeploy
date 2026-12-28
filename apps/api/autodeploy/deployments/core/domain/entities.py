from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from autodeploy.deployments.core.domain.enums import DeploymentStatus, RunStatus, Trigger
from autodeploy.deployments.core.domain.exceptions import AlreadyFinished, InvalidTransition, NotRollbackable
from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.projects.core.domain.entities import Application
from autodeploy.projects.core.domain.enums import Source
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.projects.core.domain.value_objects import AppConfig, AppJob
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity

_S = DeploymentStatus
_ENDS = {_S.FAILED, _S.CANCELLED}
# Every in-progress state may return to "queued": that is a worker restart picking the job up again.
TRANSITIONS: dict[DeploymentStatus, set[DeploymentStatus]] = {
    _S.QUEUED: {_S.CLONING, _S.DEPLOYING, *_ENDS},
    _S.CLONING: {_S.QUEUED, _S.BUILDING, *_ENDS},
    _S.BUILDING: {_S.QUEUED, _S.DEPLOYING, *_ENDS},
    _S.DEPLOYING: {_S.QUEUED, _S.HEALTH_CHECK, *_ENDS},
    _S.HEALTH_CHECK: {_S.QUEUED, _S.ACTIVE, *_ENDS},
    _S.ACTIVE: {_S.SUPERSEDED, _S.ROLLED_BACK},
}


@dataclass(slots=True, frozen=True)
class Commit:
    ref: str | None = None  # branch, tag or commit that was asked for
    sha: str | None = None  # resolved while cloning when unknown
    message: str | None = None


@dataclass(slots=True, eq=False)
class Deployment(IDEntity[DeploymentID]):
    application: Application
    trigger: Trigger
    created_by: str
    # Application settings and (encrypted) user variables as they were when the deployment was created.
    config: AppConfig
    variables: str
    created_at: datetime
    status: DeploymentStatus = DeploymentStatus.QUEUED
    image: str | None = None
    ref: str | None = None
    commit_sha: str | None = None
    commit_message: str | None = None
    rollback_of: DeploymentID | None = None
    job_id: UUID | None = None
    # GitHub's ids of its deployment and check run.
    github_id: int | None = None
    github_check_id: int | None = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @classmethod
    def create(
        cls, *, application: Application, trigger: Trigger, created_by: str, variables: str, commit: Commit
    ) -> Deployment:
        return cls(
            id=DeploymentID(),
            application=application,
            trigger=trigger,
            created_by=created_by,
            config=application.config,
            variables=variables,
            created_at=clock.now(),
            ref=commit.ref,
            commit_sha=commit.sha,
            commit_message=commit.message,
        )

    def repeat(
        self, *, application: Application, trigger: Trigger, created_by: str, image: str | None
    ) -> Deployment:
        """The same version with the same settings and variables again."""
        return Deployment(
            id=DeploymentID(),
            application=application,
            trigger=trigger,
            created_by=created_by,
            config=self.config,
            variables=self.variables,
            created_at=clock.now(),
            image=image,
            ref=self.ref,
            commit_sha=self.commit_sha,
            commit_message=self.commit_message,
        )

    def roll_back(self, created_by: str) -> Deployment:
        """A deployment that brings this one back."""
        if self.status not in (DeploymentStatus.SUPERSEDED, DeploymentStatus.ROLLED_BACK) or not self.image:
            raise NotRollbackable("Only a deployment that was live before can be rolled back to")
        result = self.repeat(
            application=self.application,
            trigger=Trigger.ROLLBACK,
            created_by=created_by,
            image=self.image,
        )
        result.rollback_of = self.id
        return result

    @property
    def container(self) -> str:
        return f"ad-{self.application.name}-{self.id.value.hex[-10:]}"

    @property
    def is_active(self) -> bool:
        return self.status is DeploymentStatus.ACTIVE

    @property
    def needs_build(self) -> bool:
        return self.config.is_built and not self.image

    @property
    def is_on_github(self) -> bool:
        return self.config.source is Source.GITHUB and self.commit_sha is not None

    def move_to(self, status: DeploymentStatus) -> None:
        if status not in TRANSITIONS.get(self.status, set()):
            raise InvalidTransition(f"A deployment cannot go from {self.status} to {status}")
        self.status = status
        if status in _ENDS or status is DeploymentStatus.ACTIVE:
            self.finished_at = clock.now()

    def ensure_in_progress(self) -> None:
        if not self.status.in_progress:
            raise AlreadyFinished("This deployment has already finished")

    def assign_job(self, job_id: UUID) -> None:
        self.job_id = job_id

    def begin(self) -> None:
        """Also after the worker stopped in the middle: it starts over."""
        if self.status is not DeploymentStatus.QUEUED:
            self.move_to(DeploymentStatus.QUEUED)
        self.started_at = clock.now()

    def record_version(self, *, image: str | None, commit_sha: str | None, message: str | None) -> None:
        self.image, self.commit_sha, self.commit_message = image, commit_sha, message

    def finish(self, status: DeploymentStatus, error: str | None) -> None:
        self.error = error
        self.move_to(status)

    def make_way_for(self, successor: Deployment) -> None:
        rolled_back = successor.trigger is Trigger.ROLLBACK
        self.move_to(DeploymentStatus.ROLLED_BACK if rolled_back else DeploymentStatus.SUPERSEDED)

    def forget_image(self) -> None:
        """It is not available for a rollback any more."""
        self.image = None

    def record_github(self, *, deployment: int | None = None, check: int | None = None) -> None:
        self.github_id = deployment or self.github_id
        self.github_check_id = check or self.github_check_id


@dataclass(slots=True, frozen=True)
class LogLine:
    deployment_id: DeploymentID
    created_at: datetime
    stage: DeploymentStatus
    line: str
    position: int = 0  # assigned when stored


@dataclass(slots=True, eq=False)
class JobRun(IDEntity[JobRunID]):
    """One run of a job of an application."""

    application_id: ApplicationID
    name: str
    command: str
    timeout_minutes: int
    created_by: str | None  # None: the schedule
    created_at: datetime
    status: RunStatus = RunStatus.QUEUED
    job_id: UUID | None = None
    started_at: datetime | None = None  # the container was started
    finished_at: datetime | None = None
    exit_code: int | None = None
    error: str | None = None
    output: str = ""

    @classmethod
    def create(cls, application_id: ApplicationID, job: AppJob, created_by: str | None) -> JobRun:
        return cls(
            id=JobRunID(),
            application_id=application_id,
            name=job.name,
            command=job.command,
            timeout_minutes=job.timeout_minutes,
            created_by=created_by,
            created_at=clock.now(),
        )

    @property
    def container(self) -> str:
        return f"ad-job-{self.id.value.hex}"

    def assign_job(self, job_id: UUID) -> None:
        self.job_id = job_id

    def ensure_in_progress(self) -> None:
        if not self.status.in_progress:
            raise AlreadyFinished("This run has already finished")

    def start(self) -> None:
        self.status, self.started_at = RunStatus.RUNNING, clock.now()

    def finish(
        self, status: RunStatus, *, output: str = "", exit_code: int | None = None, error: str | None = None
    ) -> None:
        self.status, self.finished_at = status, clock.now()
        self.output, self.exit_code, self.error = output, exit_code, error
