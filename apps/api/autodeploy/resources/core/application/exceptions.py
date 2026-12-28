from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound, UpstreamFailed


class ResourceErrorCode(StrEnum):
    RESOURCE_NOT_FOUND = auto()
    LINK_NOT_FOUND = auto()
    SERVICE_NOT_INSTALLED = auto()
    RESOURCE_NAME_TAKEN = auto()
    VARIABLE_TAKEN = auto()
    UNKNOWN_SCHEME = auto()
    RESOURCE_NOT_READY = auto()


class ResourceNotFound(NotFound):
    code: StrEnum = ResourceErrorCode.RESOURCE_NOT_FOUND


class LinkNotFound(NotFound):
    code: StrEnum = ResourceErrorCode.LINK_NOT_FOUND


class ServiceNotInstalled(Conflict):
    code: StrEnum = ResourceErrorCode.SERVICE_NOT_INSTALLED


class ResourceNameTaken(Conflict):
    code: StrEnum = ResourceErrorCode.RESOURCE_NAME_TAKEN


class VariableTaken(Conflict):
    code: StrEnum = ResourceErrorCode.VARIABLE_TAKEN


class UnknownScheme(ApplicationError):
    code: StrEnum = ResourceErrorCode.UNKNOWN_SCHEME


class ResourceNotReady(ApplicationError):
    code: StrEnum = ResourceErrorCode.RESOURCE_NOT_READY


class OldContentKept(UpstreamFailed):
    """The database may be incomplete, and what was in it before is in a file."""
