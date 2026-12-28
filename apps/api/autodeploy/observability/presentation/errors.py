from enum import StrEnum

from autodeploy.observability.core.application.exceptions import ObservabilityErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    ObservabilityErrorCode.NOT_INSTALLED: 409,
    ObservabilityErrorCode.STACK_FAILED: 502,
    ObservabilityErrorCode.INVALID_PANEL_QUERY: 400,
    ObservabilityErrorCode.DASHBOARD_NOT_FOUND: 404,
    ObservabilityErrorCode.DASHBOARD_NAME_TAKEN: 409,
    ObservabilityErrorCode.DASHBOARD_IS_BUILT_IN: 409,
    ObservabilityErrorCode.ALERT_RULE_NOT_FOUND: 404,
    ObservabilityErrorCode.ALERT_RULE_NAME_TAKEN: 409,
    ObservabilityErrorCode.ISSUE_NOT_FOUND: 404,
    ObservabilityErrorCode.WRONG_ERROR_KEY: 403,
    ObservabilityErrorCode.INVALID_ENVELOPE: 400,
    ObservabilityErrorCode.ENVELOPE_TOO_LARGE: 413,
    ObservabilityErrorCode.TOO_MANY_ERRORS: 429,
    ObservabilityErrorCode.INVALID_IMPORT: 400,
}
