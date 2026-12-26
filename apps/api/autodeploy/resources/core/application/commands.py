from dataclasses import dataclass

from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.ids import ResourceID, ResourceLinkID
from autodeploy.shared.core.application.commands import Command


@dataclass(slots=True, frozen=True)
class CreateResourceCommand(Command):
    environment_id: EnvironmentID
    name: str
    kind: ResourceKind


@dataclass(slots=True, frozen=True)
class RotateResourceCommand(Command):
    resource_id: ResourceID


@dataclass(slots=True, frozen=True)
class DeleteResourceCommand(Command):
    resource_id: ResourceID


@dataclass(slots=True, frozen=True)
class CreateLinkCommand(Command):
    application_id: ApplicationID
    resource_id: ResourceID
    variable: str | None
    scheme: str | None


@dataclass(slots=True, frozen=True)
class DeleteLinkCommand(Command):
    link_id: ResourceLinkID


@dataclass(slots=True, frozen=True)
class ProvisionResourceCommand(Command):
    resource_id: ResourceID


@dataclass(slots=True, frozen=True)
class RemoveResourceCommand(Command):
    resource_id: ResourceID


@dataclass(slots=True, frozen=True)
class CheckServicesCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class MeasureUsageCommand(Command):
    pass
