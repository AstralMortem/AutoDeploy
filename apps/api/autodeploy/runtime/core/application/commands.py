from dataclasses import dataclass

from autodeploy.projects.core.domain.enums import ControlAction
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.application.commands import Command


@dataclass(slots=True, frozen=True)
class ControlContainersCommand(Command):
    application_id: ApplicationID
    action: ControlAction


@dataclass(slots=True, frozen=True)
class RemoveApplicationCommand(Command):
    application_id: ApplicationID
    delete_volumes: bool


@dataclass(slots=True, frozen=True)
class RemoveNetworkCommand(Command):
    network: str


@dataclass(slots=True, frozen=True)
class ReconcileNetworksCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class ReportRuntimeCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class ReportServerCommand(Command):
    pass
