from dataclasses import dataclass

from autodeploy.projects.core.domain.enums import RuntimeStatus
from autodeploy.projects.core.domain.ids import ApplicationID

_STATUS = {
    "running": RuntimeStatus.RUNNING,
    "created": RuntimeStatus.STARTING,
    "restarting": RuntimeStatus.CRASHING,
}


@dataclass(slots=True, frozen=True)
class AppContainer:
    id: str
    name: str
    application_id: ApplicationID
    state: str  # as Docker calls it

    @property
    def is_running(self) -> bool:
        return self.state == "running"

    @property
    def status(self) -> RuntimeStatus:
        return _STATUS.get(self.state, RuntimeStatus.STOPPED)


@dataclass(slots=True, frozen=True)
class ContainerHealth:
    is_running: bool
    restarts: int
    exit_code: int
    address: str


@dataclass(slots=True, frozen=True)
class PlatformContainer:
    """A container of the platform that has to reach applications, or be reached by them."""

    name: str
    aliases: tuple[str, ...] = ()
