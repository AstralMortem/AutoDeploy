from dataclasses import dataclass
from uuid import UUID

from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.commands import Command


@dataclass(slots=True, frozen=True)
class DeployCommand(Command):
    application_id: ApplicationID
    created_by: str
    ref: str | None  # None: the configured branch


@dataclass(slots=True, frozen=True)
class CancelDeploymentCommand(Command):
    deployment_id: DeploymentID


@dataclass(slots=True, frozen=True)
class RollBackCommand(Command):
    deployment_id: DeploymentID
    created_by: str


@dataclass(slots=True, frozen=True)
class RunDeploymentCommand(Command):
    deployment_id: DeploymentID
    job_id: UUID
    attempt: int


@dataclass(slots=True, frozen=True)
class StartJobCommand(Command):
    application_id: ApplicationID
    name: str
    created_by: str


@dataclass(slots=True, frozen=True)
class CancelJobRunCommand(Command):
    run_id: JobRunID


@dataclass(slots=True, frozen=True)
class ScheduleJobsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class RunJobCommand(Command):
    run_id: JobRunID
    job_id: UUID
