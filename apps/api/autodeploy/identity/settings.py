import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, IPvAnyAddress
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from autodeploy.identity.models import Setting

_HOSTNAME = re.compile(r"(?!.{254})([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]")


def _hostname(value: str) -> str:
    value = value.strip().lower().rstrip(".")
    if not _HOSTNAME.fullmatch(value):
        raise ValueError("must be a hostname such as app.example.com")
    return value


Hostname = Annotated[str, AfterValidator(_hostname)]


class PlatformSettings(BaseModel):
    platform_name: str = Field(default="AutoDeploy", min_length=1, max_length=64)
    # Where this panel is served. Empty: plain HTTP on the server's IP.
    platform_domain: Hostname | None = None
    # Applications get <app>-<environment>.<apps_domain>; needs a wildcard DNS record.
    apps_domain: Hostname | None = None
    server_ip: IPvAnyAddress | None = None


async def load_settings(session: AsyncSession) -> PlatformSettings:
    return await load(session, "platform", PlatformSettings) or PlatformSettings()


async def load[T: BaseModel](session: AsyncSession, key: str, model: type[T]) -> T | None:
    row = await session.get(Setting, key)
    return model.model_validate(row.value) if row else None


async def save(session: AsyncSession, key: str, value: BaseModel) -> None:
    data = value.model_dump(mode="json")
    statement = insert(Setting).values(key=key, value=data)
    await session.execute(statement.on_conflict_do_update(index_elements=["key"], set_={"value": data}))
