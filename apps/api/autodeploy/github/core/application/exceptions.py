from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import (
    ApplicationError,
    Conflict,
    Forbidden,
    Unauthorized,
    UpstreamFailed,
)


class GitHubErrorCode(StrEnum):
    NOT_CONNECTED = auto()
    NO_PLATFORM_DOMAIN = auto()
    INVALID_STATE = auto()
    INVALID_SIGNATURE = auto()
    INVALID_WEBHOOK = auto()
    INSTALLATION_UNAVAILABLE = auto()
    PREVIEW_CLOSING = auto()
    GITHUB_FAILED = auto()


class NotConnected(Conflict):
    code: StrEnum = GitHubErrorCode.NOT_CONNECTED


class NoPlatformDomain(Conflict):
    code: StrEnum = GitHubErrorCode.NO_PLATFORM_DOMAIN


class InvalidState(Forbidden):
    code: StrEnum = GitHubErrorCode.INVALID_STATE


class InvalidSignature(Unauthorized):
    code: StrEnum = GitHubErrorCode.INVALID_SIGNATURE


class InvalidWebhook(ApplicationError):
    code: StrEnum = GitHubErrorCode.INVALID_WEBHOOK


class InstallationUnavailable(ApplicationError):
    code: StrEnum = GitHubErrorCode.INSTALLATION_UNAVAILABLE


class PreviewClosing(Conflict):
    code: StrEnum = GitHubErrorCode.PREVIEW_CLOSING


class GitHubFailed(UpstreamFailed):
    code: StrEnum = GitHubErrorCode.GITHUB_FAILED
