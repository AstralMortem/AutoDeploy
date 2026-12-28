from enum import StrEnum


class DeploymentStatus(StrEnum):
    QUEUED = "queued"
    CLONING = "cloning"
    BUILDING = "building"
    DEPLOYING = "deploying"
    HEALTH_CHECK = "health_check"
    ACTIVE = "active"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SUPERSEDED = "superseded"
    ROLLED_BACK = "rolled_back"

    @property
    def in_progress(self) -> bool:
        return self in IN_PROGRESS


IN_PROGRESS = (
    DeploymentStatus.QUEUED,
    DeploymentStatus.CLONING,
    DeploymentStatus.BUILDING,
    DeploymentStatus.DEPLOYING,
    DeploymentStatus.HEALTH_CHECK,
)


class Trigger(StrEnum):
    MANUAL = "manual"
    PUSH = "push"
    PULL_REQUEST = "pull_request"
    ROLLBACK = "rollback"
    CREDENTIALS = "credentials"
    RESTORE = "restore"


class RunStatus(StrEnum):
    """Of a job of an application."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def in_progress(self) -> bool:
        return self in (RunStatus.QUEUED, RunStatus.RUNNING)
