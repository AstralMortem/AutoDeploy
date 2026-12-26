from enum import StrEnum, auto

from autodeploy.shared.core.domain.exceptions import DomainError


class ResourceDomainErrorCode(StrEnum):
    RESOURCE_BUSY = auto()
    RESOURCE_IN_USE = auto()
    WRONG_ENVIRONMENT = auto()


class ResourceBusy(DomainError):
    code: StrEnum = ResourceDomainErrorCode.RESOURCE_BUSY


class ResourceInUse(DomainError):
    code: StrEnum = ResourceDomainErrorCode.RESOURCE_IN_USE


class WrongEnvironment(DomainError):
    code: StrEnum = ResourceDomainErrorCode.WRONG_ENVIRONMENT
