from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from autodeploy.deployments.core.domain.entities import Deployment, JobRun, LogLine
from autodeploy.deployments.core.domain.ids import DeploymentID, JobRunID
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.shared.core.domain.repository import IRepository


class IDeploymentRepository(IRepository[Deployment, DeploymentID], Protocol):
    async def get_active(self, application_id: ApplicationID) -> Deployment | None: ...

    async def list_newest(
        self,
        limit: int,
        application_id: ApplicationID | None = None,
        before: DeploymentID | None = None,
        among: Iterable[ApplicationID] | None = None,
    ) -> list[Deployment]: ...

    async def list_queued(self, application_id: ApplicationID) -> list[Deployment]: ...

    async def list_with_image(self, application_id: ApplicationID) -> list[Deployment]:
        """Those that were live, newest first."""
        ...

    async def fail_unfinished(self, error: str) -> None: ...


class IDeploymentLogRepository(Protocol):
    async def add(self, lines: list[LogLine]) -> None: ...
    async def list_after(self, deployment_id: DeploymentID, position: int, limit: int) -> list[LogLine]: ...
    async def purge(self, before: datetime) -> None: ...


class IJobRunRepository(IRepository[JobRun, JobRunID], Protocol):
    async def list_newest(self, application_id: ApplicationID, name: str, limit: int) -> list[JobRun]: ...

    async def get_newest(self, application_id: ApplicationID) -> dict[str, JobRun]:
        """The last run of each job."""
        ...

    async def is_running(self, application_id: ApplicationID, name: str) -> bool: ...
    async def list_lost(self) -> list[JobRun]:
        """Unfinished, but nothing in the queue will finish them."""
        ...

    async def prune(self, application_id: ApplicationID, name: str, keep: int) -> None: ...
    async def fail_unfinished(self, error: str) -> None: ...
