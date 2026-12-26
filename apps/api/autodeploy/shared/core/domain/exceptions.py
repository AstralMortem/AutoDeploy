from enum import StrEnum, auto
from typing import Any


class DomainErrorCode(StrEnum):
    DOMAIN_ERROR = auto()
    VALIDATION_ERROR = auto()


class DomainError(Exception):
    """A broken invariant. The message is safe to show to the user."""

    code: StrEnum = DomainErrorCode.DOMAIN_ERROR

    def __init__(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(msg)
        self.extra = extra or {}


class ValidationError(DomainError):
    code: StrEnum = DomainErrorCode.VALIDATION_ERROR
