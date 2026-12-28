from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class Level(StrEnum):
    VIEWER = "viewer"
    EDITOR = "editor"


@dataclass(slots=True, frozen=True)
class Access:
    """The projects a user works with."""

    levels: Mapping[UUID, Level] | None  # None: an administrator, who sees everything
    names: Mapping[str, UUID] = field(default_factory=dict)  # of all projects

    @property
    def projects(self) -> frozenset[UUID] | None:
        return None if self.levels is None else frozenset(self.levels)

    def sees(self, project_id: UUID | None) -> bool:
        return self.levels is None or project_id in self.levels

    def sees_named(self, title: str) -> bool:
        """Dashboards and alert rules of a project have its name in front. The others are for administrators,
        because a query can read the logs of every project."""
        owners = [name for name in self.names if title.startswith(f"{name}: ")]
        return self.sees(self.names[max(owners, key=len)] if owners else None)
