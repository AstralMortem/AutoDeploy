from typing import Protocol

from autodeploy.observability.core.domain.entities import Dashboard
from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.shared.core.domain.repository import IRepository


class IDashboardRepository(IRepository[Dashboard, DashboardID], Protocol):
    async def list_all(self) -> list[Dashboard]: ...
