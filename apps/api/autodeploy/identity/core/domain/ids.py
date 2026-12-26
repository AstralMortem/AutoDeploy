from dataclasses import dataclass

from autodeploy.shared.core.domain.value_objects import UuidVO


@dataclass(slots=True, frozen=True)
class UserID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class SessionID(UuidVO):
    pass
