from abc import ABC
from dataclasses import dataclass
from typing import Any

from autodeploy.shared.core.domain.value_objects import DefaultVO


@dataclass(slots=True, eq=False)
class IDEntity[ID: DefaultVO[Any]](ABC):
    id: ID

    def __hash__(self) -> int:
        return hash(self.id)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, IDEntity) and self.id == other.id
