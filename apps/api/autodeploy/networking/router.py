from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select

from autodeploy.core.crypto import encrypt
from autodeploy.core.db import Db, get_or_404
from autodeploy.identity.auth import current_user, require_admin
from autodeploy.identity.models import Setting
from autodeploy.identity.settings import Hostname, load, save
from autodeploy.networking import cloudflare, service
from autodeploy.networking.cloudflare import Cloudflare
from autodeploy.networking.models import Domain
from autodeploy.projects.service import get_application

router = APIRouter(dependencies=[Depends(current_user)])


class DomainIn(BaseModel):
    hostname: Hostname | None = None  # empty: generate one
    https: bool = True


class DomainOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hostname: str
    https: bool
    verified: bool
    message: str | None


class CloudflareIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    proxied: bool = False


class CloudflareStatus(BaseModel):
    connected: bool
    proxied: bool = False


@router.get("/applications/{application_id}/domains", tags=["domains"])
async def list_domains(application_id: UUID, db: Db) -> list[DomainOut]:
    await get_application(db, application_id)
    query = select(Domain).where(Domain.application_id == application_id).order_by(Domain.created_at)
    return [DomainOut.model_validate(row) for row in await db.scalars(query)]


@router.post("/applications/{application_id}/domains", tags=["domains"], status_code=201)
async def add_domain(application_id: UUID, body: DomainIn, db: Db) -> DomainOut:
    application = await get_application(db, application_id)
    return DomainOut.model_validate(await service.add_domain(db, application, body.hostname, body.https))


@router.delete("/domains/{domain_id}", tags=["domains"], status_code=204)
async def remove_domain(domain_id: UUID, db: Db) -> None:
    await service.remove_domain(db, await get_or_404(db, Domain, domain_id))


@router.get("/settings/cloudflare", tags=["settings"])
async def cloudflare_status(db: Db) -> CloudflareStatus:
    account = await load(db, "cloudflare", Cloudflare)
    return CloudflareStatus(connected=account is not None, proxied=bool(account and account.proxied))


@router.put("/settings/cloudflare", tags=["settings"], status_code=204, dependencies=[Depends(require_admin)])
async def connect_cloudflare(body: CloudflareIn, db: Db) -> None:
    await cloudflare.call(body.token, "GET", "/zones", params={"per_page": 5})  # fails for a wrong token
    await save(db, "cloudflare", Cloudflare(token=encrypt(body.token), proxied=body.proxied))


@router.delete(
    "/settings/cloudflare", tags=["settings"], status_code=204, dependencies=[Depends(require_admin)]
)
async def disconnect_cloudflare(db: Db) -> None:
    await db.execute(delete(Setting).where(Setting.key == "cloudflare"))
