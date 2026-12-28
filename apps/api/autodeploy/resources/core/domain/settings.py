from dataclasses import dataclass

from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class ServiceStatus:
    installed: bool = False
    healthy: bool = False
    error: str | None = None


@dataclass(slots=True, frozen=True)
class ServicesStatus(SettingsDocument):
    """Written by the worker, read by the API."""

    KEY = "services"

    services: dict[str, ServiceStatus]

    def of(self, kind: ResourceKind) -> ServiceStatus:
        return self.services.get(kind, ServiceStatus())  # reported before this kind existed
