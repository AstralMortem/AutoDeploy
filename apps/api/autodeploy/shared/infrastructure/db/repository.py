from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.shared.core.domain.entities import IDEntity
from autodeploy.shared.core.domain.repository import IRepository
from autodeploy.shared.core.domain.value_objects import DefaultVO
from autodeploy.shared.infrastructure.db.orm import EntityORM


class BaseSARepository[E: IDEntity[Any], M: EntityORM, ID: DefaultVO[Any]](IRepository[E, ID]):
    """Entities in, entities out. Every write is flushed: tables of other modules have no ORM
    relationship that would tell SQLAlchemy which row has to exist first."""

    orm_model: type[M]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def map_to_entity(self, model: M) -> E:
        raise NotImplementedError

    def update_model(self, model: M, entity: E) -> None:
        raise NotImplementedError

    async def get(self, id: ID) -> E | None:
        return await self._first(select(self.orm_model).where(self.orm_model.id == id.value))

    async def add(self, entity: E) -> None:
        model = self.orm_model(id=entity.id.value)
        self.update_model(model, entity)
        self._session.add(model)
        await self._session.flush()

    async def update(self, entity: E) -> None:
        """Writes only columns that changed since this transaction read the row."""
        self.update_model(await self._session.get_one(self.orm_model, entity.id.value), entity)
        await self._session.flush()

    async def delete(self, entity: E) -> None:
        await self._session.execute(delete(self.orm_model).where(self.orm_model.id == entity.id.value))

    async def _first(self, query: Select[M]) -> E | None:
        found = await self._all(query.limit(1))
        return found[0] if found else None

    async def _all(self, query: Select[M]) -> list[E]:
        models = (await self._session.scalars(query)).all()
        # SQLAlchemy forgets rows nobody refers to. `update` has to compare with what was read here:
        # reading again would overwrite what others changed meanwhile.
        self._session.info.setdefault("loaded", []).extend(models)
        return await self._map(models)

    async def _map(self, models: Sequence[M]) -> list[E]:
        return [self.map_to_entity(model) for model in models]

    async def _exists(self, query: Select[Any]) -> bool:
        return await self._session.scalar(query.limit(1)) is not None
