from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, NotFound


class DeploymentErrorCode(StrEnum):
    DEPLOYMENT_NOT_FOUND = auto()
    NO_COMMITS = auto()
    BUILD_FAILED = auto()
    DEPLOYMENT_FAILED = auto()


class DeploymentNotFound(NotFound):
    code: StrEnum = DeploymentErrorCode.DEPLOYMENT_NOT_FOUND


class NoCommits(ApplicationError):
    code: StrEnum = DeploymentErrorCode.NO_COMMITS


class BuildFailed(ApplicationError):
    code: StrEnum = DeploymentErrorCode.BUILD_FAILED


class DeploymentFailed(ApplicationError):
    code: StrEnum = DeploymentErrorCode.DEPLOYMENT_FAILED
