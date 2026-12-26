from enum import StrEnum

from autodeploy.resources.core.application.exceptions import ResourceErrorCode
from autodeploy.resources.core.domain.exceptions import ResourceDomainErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    ResourceErrorCode.RESOURCE_NOT_FOUND: 404,
    ResourceErrorCode.LINK_NOT_FOUND: 404,
    ResourceErrorCode.SERVICE_NOT_INSTALLED: 409,
    ResourceErrorCode.RESOURCE_NAME_TAKEN: 409,
    ResourceErrorCode.VARIABLE_TAKEN: 409,
    ResourceErrorCode.UNKNOWN_SCHEME: 400,
    ResourceErrorCode.RESOURCE_NOT_READY: 400,
    ResourceDomainErrorCode.RESOURCE_BUSY: 409,
    ResourceDomainErrorCode.RESOURCE_IN_USE: 409,
    ResourceDomainErrorCode.WRONG_ENVIRONMENT: 400,
}
