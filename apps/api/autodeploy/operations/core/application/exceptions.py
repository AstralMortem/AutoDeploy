from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import ApplicationError, NotFound, UpstreamFailed


class OperationsErrorCode(StrEnum):
    BACKUP_NOT_FOUND = auto()
    NOT_RESTORABLE = auto()
    BACKUP_FAILED = auto()
    RESTORE_FAILED = auto()
    REMOTE_REFUSED = auto()
    CHANNEL_NOT_FOUND = auto()
    CHANNEL_NEEDS_SECRET = auto()
    NOTIFICATION_FAILED = auto()


class BackupNotFound(NotFound):
    code: StrEnum = OperationsErrorCode.BACKUP_NOT_FOUND


class NotRestorable(ApplicationError):
    code: StrEnum = OperationsErrorCode.NOT_RESTORABLE


class BackupFailed(ApplicationError):
    code: StrEnum = OperationsErrorCode.BACKUP_FAILED


class RestoreFailed(ApplicationError):
    code: StrEnum = OperationsErrorCode.RESTORE_FAILED


class RemoteRefused(UpstreamFailed):
    """The bucket cannot be used."""

    code: StrEnum = OperationsErrorCode.REMOTE_REFUSED


class ChannelNotFound(NotFound):
    code: StrEnum = OperationsErrorCode.CHANNEL_NOT_FOUND


class ChannelNeedsSecret(ApplicationError):
    code: StrEnum = OperationsErrorCode.CHANNEL_NEEDS_SECRET


class NotificationFailed(UpstreamFailed):
    code: StrEnum = OperationsErrorCode.NOTIFICATION_FAILED
