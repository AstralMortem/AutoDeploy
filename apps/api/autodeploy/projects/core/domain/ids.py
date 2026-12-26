from dataclasses import dataclass

from autodeploy.shared.core.domain.value_objects import UuidVO


@dataclass(slots=True, frozen=True)
class ProjectID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class EnvironmentID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class ApplicationID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class VariableID(UuidVO):
    pass
