from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, Conflict, NotFound


class OperationsErrorCode(StrEnum):
    BACKUP_NOT_FOUND = auto()
    NOT_RESTORABLE = auto()
    BACKUP_FAILED = auto()
    RESTORE_FAILED = auto()
    NOTIFICATIONS_NOT_SET = auto()


class BackupNotFound(NotFound):
    code: StrEnum = OperationsErrorCode.BACKUP_NOT_FOUND


class NotRestorable(ApplicationError):
    code: StrEnum = OperationsErrorCode.NOT_RESTORABLE


class BackupFailed(ApplicationError):
    code: StrEnum = OperationsErrorCode.BACKUP_FAILED


class RestoreFailed(ApplicationError):
    code: StrEnum = OperationsErrorCode.RESTORE_FAILED


class NotificationsNotSet(Conflict):
    code: StrEnum = OperationsErrorCode.NOTIFICATIONS_NOT_SET
