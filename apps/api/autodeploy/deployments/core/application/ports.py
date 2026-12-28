from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Protocol

from autodeploy.deployments.core.domain.entities import Commit
from autodeploy.deployments.core.domain.repository import (
    IDeploymentLogRepository,
    IDeploymentRepository,
    IJobRunRepository,
)
from autodeploy.operations.core.domain.repository import IEventRepository
from autodeploy.projects.core.application.ports import IApplicationsUnitOfWork
from autodeploy.projects.core.domain.repository import IVariableRepository
from autodeploy.projects.core.domain.value_objects import AppConfig
from autodeploy.resources.core.domain.repository import IResourceRepository


class IDeploymentsUnitOfWork(IApplicationsUnitOfWork, Protocol):
    @property
    def deployments(self) -> IDeploymentRepository: ...
    @property
    def deployment_logs(self) -> IDeploymentLogRepository: ...
    @property
    def job_runs(self) -> IJobRunRepository: ...
    @property
    def variables(self) -> IVariableRepository: ...
    @property
    def resources(self) -> IResourceRepository: ...
    @property
    def events(self) -> IEventRepository: ...


type OnLine = Callable[[str], None]


class IWorkspace(Protocol):
    """A temporary directory with the source of one build. Everything in it is untrusted."""

    async def clone(self, url: str, ref: str, token: str | None, on_line: OnLine) -> Commit:
        """Fetch one commit, without history."""
        ...

    async def build(
        self,
        config: AppConfig,
        image: str,
        *,
        labels: dict[str, str],
        arguments: dict[str, str],
        secrets: dict[str, str],
        on_line: OnLine,
    ) -> None:
        """`arguments` may end up in the image's history; `secrets` never do."""
        ...


class IBuilder(Protocol):
    def workspace(self) -> AbstractAsyncContextManager[IWorkspace]: ...


class IInstallationTokens(Protocol):
    async def installation_token(self, installation_id: int) -> str: ...


class IHealthProbe(Protocol):
    async def check(self, address: str, port: int, path: str | None) -> str:
        """Empty when healthy, otherwise the reason."""
        ...
