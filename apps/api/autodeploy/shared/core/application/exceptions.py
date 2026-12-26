from enum import StrEnum, auto
from typing import Any


class ApplicationErrorCode(StrEnum):
    APPLICATION_ERROR = auto()
    NOT_FOUND = auto()
    CONFLICT = auto()
    FORBIDDEN = auto()
    UNAUTHORIZED = auto()
    RATE_LIMITED = auto()
    UPSTREAM_FAILED = auto()


class ApplicationError(Exception):
    """An expected failure of a use case. The message is safe to show to the user."""

    code: StrEnum = ApplicationErrorCode.APPLICATION_ERROR

    def __init__(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(msg)
        self.extra = extra or {}


class NotFound(ApplicationError):
    code: StrEnum = ApplicationErrorCode.NOT_FOUND


class Conflict(ApplicationError):
    code: StrEnum = ApplicationErrorCode.CONFLICT


class Forbidden(ApplicationError):
    code: StrEnum = ApplicationErrorCode.FORBIDDEN


class Unauthorized(ApplicationError):
    code: StrEnum = ApplicationErrorCode.UNAUTHORIZED


class RateLimited(ApplicationError):
    code: StrEnum = ApplicationErrorCode.RATE_LIMITED


class UpstreamFailed(ApplicationError):
    """GitHub, Cloudflare, Docker or another dependency refused or failed."""

    code: StrEnum = ApplicationErrorCode.UPSTREAM_FAILED
