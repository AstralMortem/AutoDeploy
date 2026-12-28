from dataclasses import dataclass, field
from typing import Any

from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.github.core.domain.entities import DeliveryID, Installation
from autodeploy.observability.core.application.commands import CreateDashboardCommand, SaveAlertRuleCommand
from autodeploy.projects.core.application.commands import VariableInput
from autodeploy.projects.core.domain.ids import EnvironmentID
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.application.commands import Command, CommandResultDTO


@dataclass(slots=True, frozen=True)
class StartManifestCommand(Command):
    organization: str | None


@dataclass(slots=True, frozen=True)
class FinishManifestCommand(Command):
    code: str = field(repr=False)
    state: str = field(repr=False)


@dataclass(slots=True, frozen=True)
class DisconnectCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class SyncInstallationsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class ReceiveWebhookCommand(Command):
    delivery_id: str
    event: str
    signature: str
    body: bytes = field(repr=False)


@dataclass(slots=True, frozen=True)
class ApplyPushCommand(Command):
    delivery_id: DeliveryID
    repository: str
    branch: str
    commit: str
    message: str
    author: str
    files: list[str] | None  # None: unknown


@dataclass(slots=True, frozen=True)
class UpdatePreviewsCommand(Command):
    """A pull request was opened, or its branch changed."""

    delivery_id: DeliveryID
    repository: str
    number: int
    base: str
    branch: str
    commit: str
    title: str
    author: str


@dataclass(slots=True, frozen=True)
class ClosePreviewsCommand(Command):
    delivery_id: DeliveryID
    repository: str
    number: int


@dataclass(slots=True, frozen=True)
class ApplyInstallationCommand(Command):
    delivery_id: DeliveryID
    action: str
    installation: Installation


@dataclass(slots=True, frozen=True)
class RenameRepositoryCommand(Command):
    delivery_id: DeliveryID
    old: str
    new: str


@dataclass(slots=True, frozen=True)
class SweepPreviewsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class ReportDeploymentCommand(Command):
    deployment_id: DeploymentID


@dataclass(slots=True, frozen=True)
class PurgeEventsCommand(Command):
    pass


@dataclass(slots=True, frozen=True)
class ManifestResultDTO(CommandResultDTO):
    """The browser posts `manifest` to `url`; GitHub then shows a one-click confirmation."""

    url: str
    manifest: dict[str, Any]


@dataclass(slots=True, frozen=True)
class ServiceUse:
    name: str
    variable: str | None  # None: the default of its kind
    scheme: str | None


@dataclass(slots=True, frozen=True)
class BlueprintApplication:
    name: str
    config: AppConfig
    services: list[ServiceUse]
    variables: list[VariableInput]
    domains: list[str]


@dataclass(slots=True, frozen=True)
class BlueprintContent:
    services: dict[str, ResourceKind]
    applications: list[BlueprintApplication]
    # Named as in the file. $project in them is replaced.
    dashboards: list[CreateDashboardCommand]
    rules: list[SaveAlertRuleCommand]


@dataclass(slots=True, frozen=True)
class CreateFromBlueprintCommand(Command):
    name: str
    description: str
    content: BlueprintContent
    created_by: str


@dataclass(slots=True, frozen=True)
class ApplyBlueprintCommand(Command):
    environment_id: EnvironmentID
    content: BlueprintContent
    created_by: str
    only_new: bool = False  # refuse instead of changing what is there
