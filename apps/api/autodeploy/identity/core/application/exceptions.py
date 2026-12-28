from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import (
    Conflict,
    Forbidden,
    NotFound,
    RateLimited,
    Unauthorized,
)


class IdentityErrorCode(StrEnum):
    USER_NOT_FOUND = auto()
    USER_ALREADY_EXISTS = auto()
    LAST_ADMIN = auto()
    NOT_SIGNED_IN = auto()
    ADMIN_REQUIRED = auto()
    EDITOR_REQUIRED = auto()
    INVALID_CREDENTIALS = auto()
    WRONG_PASSWORD = auto()
    TOO_MANY_LOGINS = auto()
    INVALID_SETUP_TOKEN = auto()
    ALREADY_SET_UP = auto()
    API_TOKEN_NOT_FOUND = auto()
    INVALID_API_TOKEN = auto()
    READ_ONLY_API_TOKEN = auto()


class UserNotFound(NotFound):
    code: StrEnum = IdentityErrorCode.USER_NOT_FOUND


class UserAlreadyExists(Conflict):
    code: StrEnum = IdentityErrorCode.USER_ALREADY_EXISTS


class LastAdmin(Conflict):
    code: StrEnum = IdentityErrorCode.LAST_ADMIN


class NotSignedIn(Unauthorized):
    code: StrEnum = IdentityErrorCode.NOT_SIGNED_IN


class AdminRequired(Forbidden):
    code: StrEnum = IdentityErrorCode.ADMIN_REQUIRED


class EditorRequired(Forbidden):
    code: StrEnum = IdentityErrorCode.EDITOR_REQUIRED


class InvalidCredentials(Unauthorized):
    code: StrEnum = IdentityErrorCode.INVALID_CREDENTIALS


class WrongPassword(Forbidden):
    code: StrEnum = IdentityErrorCode.WRONG_PASSWORD


class TooManyLogins(RateLimited):
    code: StrEnum = IdentityErrorCode.TOO_MANY_LOGINS


class InvalidSetupToken(Forbidden):
    code: StrEnum = IdentityErrorCode.INVALID_SETUP_TOKEN


class AlreadySetUp(Conflict):
    code: StrEnum = IdentityErrorCode.ALREADY_SET_UP


class ApiTokenNotFound(NotFound):
    code: StrEnum = IdentityErrorCode.API_TOKEN_NOT_FOUND


class InvalidApiToken(Unauthorized):
    code: StrEnum = IdentityErrorCode.INVALID_API_TOKEN


class ReadOnlyApiToken(Forbidden):
    code: StrEnum = IdentityErrorCode.READ_ONLY_API_TOKEN
