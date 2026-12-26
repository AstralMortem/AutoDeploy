from dataclasses import dataclass

from autodeploy.shared.core.domain.value_objects import UuidVO


@dataclass(slots=True, frozen=True)
class EventID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class ChannelID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class AuditEntryID(UuidVO):
    pass
