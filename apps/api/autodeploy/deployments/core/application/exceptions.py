from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound


class DeploymentErrorCode(StrEnum):
    DEPLOYMENT_NOT_FOUND = auto()
    NO_COMMITS = auto()
    BUILD_FAILED = auto()
    DEPLOYMENT_FAILED = auto()
    JOB_NOT_FOUND = auto()
    JOB_RUNNING = auto()
    NOT_DEPLOYED = auto()


class DeploymentNotFound(NotFound):
    code: StrEnum = DeploymentErrorCode.DEPLOYMENT_NOT_FOUND


class NoCommits(ApplicationError):
    code: StrEnum = DeploymentErrorCode.NO_COMMITS


class BuildFailed(ApplicationError):
    code: StrEnum = DeploymentErrorCode.BUILD_FAILED


class DeploymentFailed(ApplicationError):
    code: StrEnum = DeploymentErrorCode.DEPLOYMENT_FAILED


class JobNotFound(NotFound):
    code: StrEnum = DeploymentErrorCode.JOB_NOT_FOUND


class JobRunning(Conflict):
    code: StrEnum = DeploymentErrorCode.JOB_RUNNING


class NotDeployed(Conflict):
    code: StrEnum = DeploymentErrorCode.NOT_DEPLOYED
