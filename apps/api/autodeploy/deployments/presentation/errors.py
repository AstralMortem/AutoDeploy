from enum import StrEnum

from autodeploy.deployments.core.application.exceptions import DeploymentErrorCode
from autodeploy.deployments.core.domain.exceptions import DeploymentDomainErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    DeploymentErrorCode.DEPLOYMENT_NOT_FOUND: 404,
    DeploymentErrorCode.NO_COMMITS: 400,
    DeploymentErrorCode.BUILD_FAILED: 400,
    DeploymentErrorCode.DEPLOYMENT_FAILED: 400,
    DeploymentDomainErrorCode.INVALID_TRANSITION: 409,
    DeploymentDomainErrorCode.NOT_ROLLBACKABLE: 409,
    DeploymentDomainErrorCode.ALREADY_FINISHED: 409,
}
