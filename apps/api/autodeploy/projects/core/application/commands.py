from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from autodeploy.identity.core.domain.access import Level
from autodeploy.projects.core.domain.enums import ControlAction
from autodeploy.projects.core.domain.ids import ApplicationID, EnvironmentID, ProjectID
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.shared.core.application.commands import Command


@dataclass(slots=True, frozen=True)
class CreateProjectCommand(Command):
    name: str
    description: str


@dataclass(slots=True, frozen=True)
class UpdateProjectCommand(Command):
    project_id: ProjectID
    name: str
    description: str


@dataclass(slots=True, frozen=True)
class DeleteProjectCommand(Command):
    project_id: ProjectID


@dataclass(slots=True, frozen=True)
class CreateEnvironmentCommand(Command):
    project_id: ProjectID
    name: str


@dataclass(slots=True, frozen=True)
class SetPreviewsCommand(Command):
    environment_id: EnvironmentID
    enabled: bool


@dataclass(slots=True, frozen=True)
class DeleteEnvironmentCommand(Command):
    environment_id: EnvironmentID


@dataclass(slots=True, frozen=True)
class CreateApplicationCommand(Command):
    environment_id: EnvironmentID
    name: str
    config: AppConfig


@dataclass(slots=True, frozen=True)
class UpdateApplicationCommand(Command):
    application_id: ApplicationID
    changes: dict[str, Any]


@dataclass(slots=True, frozen=True)
class DeleteApplicationCommand(Command):
    application_id: ApplicationID
    delete_volumes: bool


@dataclass(slots=True, frozen=True)
class ControlApplicationCommand(Command):
    application_id: ApplicationID
    action: ControlAction


@dataclass(slots=True, frozen=True)
class VariableInput:
    name: str
    value: str | None = field(repr=False)  # None keeps the stored value
    is_secret: bool
    is_build: bool


@dataclass(slots=True, frozen=True)
class ReplaceVariablesCommand(Command):
    application_id: ApplicationID
    variables: list[VariableInput]


@dataclass(slots=True, frozen=True)
class ImportVariablesCommand(Command):
    application_id: ApplicationID
    text: str = field(repr=False)
    is_secret: bool


@dataclass(slots=True, frozen=True)
class SetMemberCommand(Command):
    project_id: ProjectID
    user_id: UUID
    level: Level


@dataclass(slots=True, frozen=True)
class RemoveMemberCommand(Command):
    project_id: ProjectID
    user_id: UUID
