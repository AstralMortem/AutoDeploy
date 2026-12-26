from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import Conflict, UpstreamFailed


class ObservabilityErrorCode(StrEnum):
    NOT_INSTALLED = auto()
    STACK_FAILED = auto()


class NotInstalled(Conflict):
    code: StrEnum = ObservabilityErrorCode.NOT_INSTALLED


class StackFailed(UpstreamFailed):
    code: StrEnum = ObservabilityErrorCode.STACK_FAILED
