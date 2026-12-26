import asyncio
from types import TracebackType
from typing import Self

from autodeploy.deployments.core.application.ports import IDeploymentsUnitOfWork
from autodeploy.deployments.core.domain.entities import LogLine
from autodeploy.deployments.core.domain.enums import DeploymentStatus
from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.shared.core.domain import clock

MAX_LINES = 20_000
MAX_LENGTH = 4_000


class DeploymentLogger:
    """Collects lines and stores them in batches, with secret values masked.

    Needs a unit of work of its own: it writes while the deployment's is in use.
    """

    def __init__(self, uow: IDeploymentsUnitOfWork, deployment_id: DeploymentID, secrets: set[str]) -> None:
        self._uow = uow
        self.deployment_id = deployment_id
        self.secrets: list[str] = []
        for secret in secrets:
            self.hide(secret)
        self.stage = DeploymentStatus.QUEUED
        self._buffer: list[LogLine] = []
        self._count = 0
        self._writing = asyncio.Lock()
        self._flusher: asyncio.Task[None] | None = None

    def hide(self, secret: str) -> None:
        # Short values ("1", "true") would mask ordinary text. Longest first, for secrets inside secrets.
        if len(secret) >= 6:
            self.secrets = sorted({*self.secrets, secret}, key=len, reverse=True)

    def write(self, line: str) -> None:
        self._count += 1
        if self._count > MAX_LINES:
            return
        if self._count == MAX_LINES:
            line = f"Log truncated after {MAX_LINES} lines"
        for secret in self.secrets:
            line = line.replace(secret, "***")
        # Postgres text cannot hold NUL.
        line = line.replace("\0", "")[:MAX_LENGTH]
        self._buffer.append(
            LogLine(deployment_id=self.deployment_id, created_at=clock.now(), stage=self.stage, line=line)
        )

    async def flush(self) -> None:
        async with self._writing:
            if self._buffer:
                batch, self._buffer = self._buffer, []
                async with self._uow:
                    await self._uow.deployment_logs.add(batch)
                    await self._uow.commit()

    async def _flush_forever(self) -> None:
        while True:
            await asyncio.sleep(0.5)
            await self.flush()

    async def __aenter__(self) -> Self:
        self._flusher = asyncio.create_task(self._flush_forever())
        return self

    async def __aexit__(
        self, _: type[BaseException] | None, __: BaseException | None, ___: TracebackType | None
    ) -> None:
        if self._flusher:
            self._flusher.cancel()
            await asyncio.gather(self._flusher, return_exceptions=True)
        await self.flush()
