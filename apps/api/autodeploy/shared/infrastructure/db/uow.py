from types import TracebackType
from typing import Self

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.shared.core.application.exceptions import Conflict
from autodeploy.shared.core.application.ports.uow import IUnitOfWork
from autodeploy.shared.infrastructure.db.session import new_session
from autodeploy.shared.infrastructure.db.settings import SASettingsStore
from autodeploy.shared.infrastructure.jobs import SAJobQueue

log = structlog.get_logger("autodeploy.db")


class BaseSAUnitOfWork(IUnitOfWork):
    """Can be entered again after it was left, each time with a new transaction."""

    _session: AsyncSession | None = None

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("Enter the unit of work first: async with uow")
        return self._session

    async def __aenter__(self) -> Self:
        if self._session is not None:
            raise RuntimeError("This unit of work is already open")
        self._session = new_session()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        session, self._session = self.session, None
        await session.close()  # rolls back what was not committed
        if isinstance(exc_val, IntegrityError):
            log.warning("integrity error", error=str(exc_val.orig))
            raise Conflict("This conflicts with existing data") from exc_val

    async def commit(self) -> None:
        await self.session.commit()

    @property
    def settings(self) -> SASettingsStore:
        return SASettingsStore(self.session)

    @property
    def jobs(self) -> SAJobQueue:
        return SAJobQueue(self.session)
