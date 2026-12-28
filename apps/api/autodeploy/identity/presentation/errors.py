from enum import StrEnum

from autodeploy.identity.core.application.exceptions import IdentityErrorCode

ERROR_STATUS: dict[StrEnum, int] = {
    IdentityErrorCode.USER_NOT_FOUND: 404,
    IdentityErrorCode.USER_ALREADY_EXISTS: 409,
    IdentityErrorCode.LAST_ADMIN: 409,
    IdentityErrorCode.NOT_SIGNED_IN: 401,
    IdentityErrorCode.ADMIN_REQUIRED: 403,
    IdentityErrorCode.EDITOR_REQUIRED: 403,
    IdentityErrorCode.INVALID_CREDENTIALS: 401,
    IdentityErrorCode.WRONG_PASSWORD: 403,
    IdentityErrorCode.TOO_MANY_LOGINS: 429,
    IdentityErrorCode.INVALID_SETUP_TOKEN: 403,
    IdentityErrorCode.ALREADY_SET_UP: 409,
    IdentityErrorCode.API_TOKEN_NOT_FOUND: 404,
    IdentityErrorCode.INVALID_API_TOKEN: 401,
    IdentityErrorCode.READ_ONLY_API_TOKEN: 403,
}
