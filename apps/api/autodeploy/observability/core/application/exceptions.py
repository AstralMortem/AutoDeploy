from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound, UpstreamFailed


class ObservabilityErrorCode(StrEnum):
    NOT_INSTALLED = auto()
    STACK_FAILED = auto()
    INVALID_PANEL_QUERY = auto()
    DASHBOARD_NOT_FOUND = auto()
    DASHBOARD_NAME_TAKEN = auto()
    DASHBOARD_IS_BUILT_IN = auto()
    ALERT_RULE_NOT_FOUND = auto()
    ALERT_RULE_NAME_TAKEN = auto()
    ISSUE_NOT_FOUND = auto()
    WRONG_ERROR_KEY = auto()
    INVALID_ENVELOPE = auto()
    ENVELOPE_TOO_LARGE = auto()
    TOO_MANY_ERRORS = auto()
    INVALID_IMPORT = auto()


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


class AlertRuleNotFound(NotFound):
    code: StrEnum = ObservabilityErrorCode.ALERT_RULE_NOT_FOUND


class AlertRuleNameTaken(Conflict):
    code: StrEnum = ObservabilityErrorCode.ALERT_RULE_NAME_TAKEN


class IssueNotFound(NotFound):
    code: StrEnum = ObservabilityErrorCode.ISSUE_NOT_FOUND


class WrongErrorKey(ApplicationError):
    code: StrEnum = ObservabilityErrorCode.WRONG_ERROR_KEY


class InvalidEnvelope(ApplicationError):
    code: StrEnum = ObservabilityErrorCode.INVALID_ENVELOPE


class EnvelopeTooLarge(ApplicationError):
    code: StrEnum = ObservabilityErrorCode.ENVELOPE_TOO_LARGE


class TooManyErrors(ApplicationError):
    code: StrEnum = ObservabilityErrorCode.TOO_MANY_ERRORS


class InvalidImport(ApplicationError):
    code: StrEnum = ObservabilityErrorCode.INVALID_IMPORT
