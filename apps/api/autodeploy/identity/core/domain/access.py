from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID


class Level(StrEnum):
    VIEWER = "viewer"
    EDITOR = "editor"


def owner_of(title: str, projects: Iterable[str]) -> str | None:
    """The project whose name is in front, the longest one: "shop: eu" can be a project next to "shop"."""
    return max((name for name in projects if title.startswith(f"{name}: ")), key=len, default=None)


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
        owner = owner_of(title, self.names)
        return self.sees(self.names[owner] if owner else None)
