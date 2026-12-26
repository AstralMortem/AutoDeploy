from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound, UpstreamFailed


class ProjectErrorCode(StrEnum):
    PROJECT_NOT_FOUND = auto()
    ENVIRONMENT_NOT_FOUND = auto()
    APPLICATION_NOT_FOUND = auto()
    NAME_TAKEN = auto()
    ENVIRONMENT_IN_USE = auto()
    PREVIEWS_NOT_POSSIBLE = auto()
    DUPLICATE_VARIABLES = auto()
    INVALID_SETTINGS = auto()
    LOGS_UNAVAILABLE = auto()


class ProjectNotFound(NotFound):
    code: StrEnum = ProjectErrorCode.PROJECT_NOT_FOUND


class EnvironmentNotFound(NotFound):
    code: StrEnum = ProjectErrorCode.ENVIRONMENT_NOT_FOUND


class ApplicationNotFound(NotFound):
    code: StrEnum = ProjectErrorCode.APPLICATION_NOT_FOUND


class NameTaken(Conflict):
    code: StrEnum = ProjectErrorCode.NAME_TAKEN


class EnvironmentInUse(Conflict):
    code: StrEnum = ProjectErrorCode.ENVIRONMENT_IN_USE


class PreviewsNotPossible(Conflict):
    code: StrEnum = ProjectErrorCode.PREVIEWS_NOT_POSSIBLE


class DuplicateVariables(ApplicationError):
    code: StrEnum = ProjectErrorCode.DUPLICATE_VARIABLES


class InvalidSettings(ApplicationError):
    code: StrEnum = ProjectErrorCode.INVALID_SETTINGS


class LogsUnavailable(UpstreamFailed):
    code: StrEnum = ProjectErrorCode.LOGS_UNAVAILABLE
