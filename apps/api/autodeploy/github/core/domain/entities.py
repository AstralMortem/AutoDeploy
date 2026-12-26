from dataclasses import dataclass, field
from datetime import datetime

from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity
from autodeploy.shared.core.domain.value_objects import DefaultVO


@dataclass(slots=True, frozen=True)
class InstallationID(DefaultVO[int]):
    """GitHub's id."""


@dataclass(slots=True, frozen=True)
class DeliveryID(DefaultVO[str]):
    """GitHub's id of one webhook call. A redelivery repeats it."""


@dataclass(slots=True, eq=False)
class Installation(IDEntity[InstallationID]):
    account: str
    suspended: bool


@dataclass(slots=True, eq=False)
class WebhookEvent(IDEntity[DeliveryID]):
    event: str
    repository: str | None
    result: str = "received"
    created_at: datetime = field(default_factory=clock.now)
