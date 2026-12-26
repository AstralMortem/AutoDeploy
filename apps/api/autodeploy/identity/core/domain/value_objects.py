from dataclasses import dataclass

from autodeploy.shared.core.domain.value_objects import DefaultVO


@dataclass(slots=True, frozen=True)
class Email(DefaultVO[str]):
    def validate(self) -> None:
        object.__setattr__(self, "value", self.value.strip().lower())
        if "@" not in self.value:
            raise ValueError("Not an email address")


@dataclass(slots=True, frozen=True)
class HashedPassword(DefaultVO[str]):
    """Never a plaintext password."""
