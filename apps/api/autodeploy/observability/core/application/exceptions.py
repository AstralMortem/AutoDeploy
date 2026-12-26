from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound, UpstreamFailed


class ObservabilityErrorCode(StrEnum):
    NOT_INSTALLED = auto()
    STACK_FAILED = auto()
    INVALID_PANEL_QUERY = auto()
    DASHBOARD_NOT_FOUND = auto()
    DASHBOARD_NAME_TAKEN = auto()
    DASHBOARD_IS_BUILT_IN = auto()


class NotInstalled(Conflict):
    code: StrEnum = ObservabilityErrorCode.NOT_INSTALLED


class StackFailed(UpstreamFailed):
    code: StrEnum = ObservabilityErrorCode.STACK_FAILED


class InvalidPanelQuery(ApplicationError):
    code: StrEnum = ObservabilityErrorCode.INVALID_PANEL_QUERY


class DashboardNotFound(NotFound):
    code: StrEnum = ObservabilityErrorCode.DASHBOARD_NOT_FOUND


class DashboardNameTaken(Conflict):
    code: StrEnum = ObservabilityErrorCode.DASHBOARD_NAME_TAKEN


class DashboardIsBuiltIn(Conflict):
    code: StrEnum = ObservabilityErrorCode.DASHBOARD_IS_BUILT_IN
