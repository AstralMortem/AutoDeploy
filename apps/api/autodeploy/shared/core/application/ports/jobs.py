from datetime import datetime
from typing import Any, Protocol
from uuid import UUID


class IJobQueue(Protocol):
    async def enqueue(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        key: str | None = None,
        lane: str = "default",
        priority: int = 0,
        max_attempts: int = 1,
    ) -> UUID:
        """Add a job in the caller's transaction: it exists only if that transaction commits."""
        ...

    async def cancel(self, job_id: UUID | None) -> bool:
        """True when the job is running: it was asked to stop, and reports the end itself."""
        ...

    async def is_cancel_requested(self, job_id: UUID) -> bool: ...
    async def has_open(self, *kinds: str) -> bool: ...
    async def has_created_since(self, kind: str, moment: datetime) -> bool: ...
    async def purge(self, finished_before: datetime) -> None: ...
    async def drop_open(self) -> None: ...


class IWorkerCalls(Protocol):
    async def run_and_wait(self, kind: str, payload: dict[str, Any], seconds: float = 10) -> dict[str, Any]:
        """Ask the worker for something only it can do. TimeoutError or RuntimeError when it does not."""
        ...
