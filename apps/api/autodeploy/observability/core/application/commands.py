from dataclasses import dataclass

from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.shared.core.application.commands import Command


@dataclass(slots=True, frozen=True)
class CreateDashboardCommand(Command):
    name: str
    description: str
    content: DashboardContent


@dataclass(slots=True, frozen=True)
class UpdateDashboardCommand(Command):
    dashboard_id: DashboardID
    name: str
    description: str
    content: DashboardContent


@dataclass(slots=True, frozen=True)
class DeleteDashboardCommand(Command):
    dashboard_id: DashboardID
