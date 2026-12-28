from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import (
    ApplicationError,
    Conflict,
    Forbidden,
    NotFound,
    Unauthorized,
    UpstreamFailed,
)


class GitHubErrorCode(StrEnum):
    CATALOG_ENTRY_NOT_FOUND = auto()
    NOT_CONNECTED = auto()
    NO_PLATFORM_DOMAIN = auto()
    INVALID_STATE = auto()
    INVALID_SIGNATURE = auto()
    INVALID_WEBHOOK = auto()
    INSTALLATION_UNAVAILABLE = auto()
    PREVIEW_CLOSING = auto()
    GITHUB_FAILED = auto()
    BLUEPRINT_NOT_FOUND = auto()
    INVALID_BLUEPRINT = auto()
    BLUEPRINT_NOT_APPLICABLE = auto()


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


class GitHubNotFound(GitHubFailed):
    """GitHub answered 404. It also does that for what the App may not see."""


class CatalogEntryNotFound(NotFound):
    code: StrEnum = GitHubErrorCode.CATALOG_ENTRY_NOT_FOUND


class BlueprintNotFound(NotFound):
    code: StrEnum = GitHubErrorCode.BLUEPRINT_NOT_FOUND


class InvalidBlueprint(ApplicationError):
    code: StrEnum = GitHubErrorCode.INVALID_BLUEPRINT


class BlueprintNotApplicable(Conflict):
    code: StrEnum = GitHubErrorCode.BLUEPRINT_NOT_APPLICABLE
