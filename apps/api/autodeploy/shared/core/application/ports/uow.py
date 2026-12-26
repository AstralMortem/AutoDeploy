from types import TracebackType
from typing import Protocol, Self

from autodeploy.shared.core.application.ports.jobs import IJobQueue
from autodeploy.shared.core.application.ports.settings import ISettingsStore


class IUnitOfWork(Protocol):
    """One transaction. It rolls back on an error, and never commits by itself."""

    async def __aenter__(self) -> Self: ...
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    @property
    def settings(self) -> ISettingsStore: ...
    @property
    def jobs(self) -> IJobQueue: ...
