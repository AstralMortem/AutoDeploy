from enum import StrEnum, auto

from autodeploy.shared.core.domain.exceptions import DomainError


class ProjectDomainErrorCode(StrEnum):
    INVALID_ENV_FILE = auto()
    VARIABLE_NEEDS_VALUE = auto()


class InvalidEnvFile(DomainError):
    code: StrEnum = ProjectDomainErrorCode.INVALID_ENV_FILE


class VariableNeedsValue(DomainError):
    code: StrEnum = ProjectDomainErrorCode.VARIABLE_NEEDS_VALUE
