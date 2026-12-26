from dataclasses import dataclass

from autodeploy.shared.core.domain.value_objects import UuidVO


@dataclass(slots=True, frozen=True)
class ResourceID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class ResourceLinkID(UuidVO):
    pass
