from enum import StrEnum

from autodeploy.github.core.application.exceptions import GitHubErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    GitHubErrorCode.CATALOG_ENTRY_NOT_FOUND: 404,
    GitHubErrorCode.NOT_CONNECTED: 409,
    GitHubErrorCode.NO_PLATFORM_DOMAIN: 409,
    GitHubErrorCode.INVALID_STATE: 403,
    GitHubErrorCode.INVALID_SIGNATURE: 401,
    GitHubErrorCode.INVALID_WEBHOOK: 400,
    GitHubErrorCode.INSTALLATION_UNAVAILABLE: 400,
    GitHubErrorCode.PREVIEW_CLOSING: 409,
    GitHubErrorCode.GITHUB_FAILED: 502,
    GitHubErrorCode.BLUEPRINT_NOT_FOUND: 404,
    GitHubErrorCode.INVALID_BLUEPRINT: 400,
    GitHubErrorCode.BLUEPRINT_NOT_APPLICABLE: 409,
}
