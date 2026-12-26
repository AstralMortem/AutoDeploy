from sqlalchemy import select

from autodeploy.observability.core.domain.entities import Dashboard
from autodeploy.observability.core.domain.ids import DashboardID
from autodeploy.observability.core.domain.repository import IDashboardRepository
from autodeploy.observability.core.domain.value_objects import DashboardContent
from autodeploy.observability.infrastructure.orm import DashboardORM
from autodeploy.shared.infrastructure.db.repository import BaseSARepository


class SADashboardRepository(BaseSARepository[Dashboard, DashboardORM, DashboardID], IDashboardRepository):
    orm_model = DashboardORM

    def map_to_entity(self, model: DashboardORM) -> Dashboard:
        return Dashboard(
            id=DashboardID(model.id),
            name=model.name,
            description=model.description,
            content=DashboardContent.from_dict(model.content),
            created_at=model.created_at,
        )

    def update_model(self, model: DashboardORM, entity: Dashboard) -> None:
        model.name = entity.name
        model.description = entity.description
        model.content = entity.content.to_dict()
        model.created_at = entity.created_at

    async def list_all(self) -> list[Dashboard]:
        return await self._all(select(DashboardORM).order_by(DashboardORM.name))
