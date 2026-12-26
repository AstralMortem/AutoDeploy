from dataclasses import dataclass
from typing import ClassVar


@dataclass(slots=True, frozen=True)
class SettingsDocument:
    """One row of the settings table, stored as JSON under its key."""

    KEY: ClassVar[str]
