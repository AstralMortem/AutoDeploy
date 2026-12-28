from enum import StrEnum

from autodeploy.operations.core.application.exceptions import OperationsErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    OperationsErrorCode.BACKUP_NOT_FOUND: 404,
    OperationsErrorCode.NOT_RESTORABLE: 400,
    OperationsErrorCode.BACKUP_FAILED: 400,
    OperationsErrorCode.RESTORE_FAILED: 400,
    OperationsErrorCode.REMOTE_REFUSED: 502,
    OperationsErrorCode.CHANNEL_NOT_FOUND: 404,
    OperationsErrorCode.CHANNEL_NEEDS_SECRET: 400,
    OperationsErrorCode.NOTIFICATION_FAILED: 502,
}
