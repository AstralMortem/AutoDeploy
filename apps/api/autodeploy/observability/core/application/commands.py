from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from autodeploy.observability.core.domain.enums import IssueStatus
from autodeploy.observability.core.domain.ids import DashboardID, IssueID
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.projects.core.domain.ids import ApplicationID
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


@dataclass(slots=True, frozen=True)
class RecordErrorsCommand(Command):
    application_id: ApplicationID
    events: Sequence[dict[str, Any]]  # as the SDK sent them


@dataclass(slots=True, frozen=True)
class SetIssueStatusCommand(Command):
    issue_id: IssueID
    status: IssueStatus


@dataclass(slots=True, frozen=True)
class PurgeIssuesCommand(Command):
    pass
