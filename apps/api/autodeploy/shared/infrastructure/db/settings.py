from collections.abc import Hashable
from functools import lru_cache
from typing import Any, cast

from pydantic import TypeAdapter
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.shared.core.application.ports.settings import ISettingsStore
from autodeploy.shared.core.domain.settings import SettingsDocument
from autodeploy.shared.infrastructure.db.orm import SettingORM


@lru_cache
def _adapter(document: Any) -> TypeAdapter[Any]:
    return TypeAdapter(document)


class SASettingsStore(ISettingsStore):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get[D: SettingsDocument](self, document: type[D], key: str | None = None) -> D | None:
        row = await self._session.get(SettingORM, key or document.KEY, populate_existing=True)
        result: D | None = _adapter(cast(Hashable, document)).validate_python(row.value) if row else None
        return result

    async def put(self, document: SettingsDocument, key: str | None = None) -> None:
        data = _adapter(cast(Hashable, type(document))).dump_python(document, mode="json")
        statement = insert(SettingORM).values(key=key or document.KEY, value=data)
        await self._session.execute(
            statement.on_conflict_do_update(index_elements=["key"], set_={"value": data})
        )

    async def delete(self, document: type[SettingsDocument]) -> None:
        await self._session.execute(delete(SettingORM).where(SettingORM.key == document.KEY))
