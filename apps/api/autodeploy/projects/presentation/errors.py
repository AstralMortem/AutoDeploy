from enum import StrEnum

from autodeploy.projects.core.application.exceptions import ProjectErrorCode
from autodeploy.projects.core.domain.exceptions import ProjectDomainErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    ProjectErrorCode.PROJECT_NOT_FOUND: 404,
    ProjectErrorCode.ENVIRONMENT_NOT_FOUND: 404,
    ProjectErrorCode.APPLICATION_NOT_FOUND: 404,
    ProjectErrorCode.NAME_TAKEN: 409,
    ProjectErrorCode.ENVIRONMENT_IN_USE: 409,
    ProjectErrorCode.PREVIEWS_NOT_POSSIBLE: 409,
    ProjectErrorCode.DUPLICATE_VARIABLES: 400,
    ProjectErrorCode.INVALID_SETTINGS: 400,
    ProjectErrorCode.LOGS_UNAVAILABLE: 502,
    ProjectDomainErrorCode.INVALID_ENV_FILE: 400,
    ProjectDomainErrorCode.VARIABLE_NEEDS_VALUE: 400,
}
