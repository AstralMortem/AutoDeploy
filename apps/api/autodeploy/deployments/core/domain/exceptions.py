from enum import StrEnum, auto

from autodeploy.shared.core.domain.exceptions import DomainError


class DeploymentDomainErrorCode(StrEnum):
    INVALID_TRANSITION = auto()
    NOT_ROLLBACKABLE = auto()
    ALREADY_FINISHED = auto()


class InvalidTransition(DomainError):
    code: StrEnum = DeploymentDomainErrorCode.INVALID_TRANSITION


class NotRollbackable(DomainError):
    code: StrEnum = DeploymentDomainErrorCode.NOT_ROLLBACKABLE


class AlreadyFinished(DomainError):
    code: StrEnum = DeploymentDomainErrorCode.ALREADY_FINISHED
