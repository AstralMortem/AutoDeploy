from enum import StrEnum

from autodeploy.observability.core.application.exceptions import ObservabilityErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    ObservabilityErrorCode.NOT_INSTALLED: 409,
    ObservabilityErrorCode.STACK_FAILED: 502,
}
