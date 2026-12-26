from dataclasses import dataclass, field
from uuid import UUID, uuid7

from autodeploy.shared.core.domain.exceptions import ValidationError


@dataclass(slots=True, frozen=True)
class ValueObject:
    def __post_init__(self) -> None:
        try:
            self.validate()
        except (TypeError, ValueError) as error:
            raise ValidationError(str(error)) from error

    def validate(self) -> None:
        pass


@dataclass(slots=True, frozen=True)
class DefaultVO[T](ValueObject):
    value: T

    def __str__(self) -> str:
        return str(self.value)


@dataclass(slots=True, frozen=True)
class UuidVO(DefaultVO[UUID]):
    """UUIDv7: sorts by creation time."""

    value: UUID = field(default_factory=uuid7)
