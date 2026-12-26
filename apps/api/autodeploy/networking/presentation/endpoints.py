from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from autodeploy.identity.presentation.security import current_user, require_admin
from autodeploy.networking.core.application.commands import DisconnectCloudflareCommand, RemoveDomainCommand
from autodeploy.networking.core.application.queries import GetCloudflareStatusQuery, ListDomainsQuery
from autodeploy.networking.core.domain.ids import DomainID
from autodeploy.networking.infrastructure.verifier import PATH
from autodeploy.networking.presentation import providers
from autodeploy.networking.presentation.schemas import CloudflareIn, CloudflareStatus, DomainIn, DomainOut
from autodeploy.projects.core.domain.ids import ApplicationID

router = APIRouter(dependencies=[Depends(current_user)])
root_router = APIRouter(include_in_schema=False)


@root_router.get(PATH)
async def well_known(verifier: providers.Verifier) -> PlainTextResponse:
    return PlainTextResponse(verifier.fingerprint())


@router.get("/applications/{application_id}/domains", tags=["domains"])
async def list_domains(application_id: UUID, handler: providers.ListDomains) -> list[DomainOut]:
    domains = await handler.handle(ListDomainsQuery(ApplicationID(application_id)))
    return [DomainOut.from_dto(domain) for domain in domains]


@router.post("/applications/{application_id}/domains", tags=["domains"], status_code=201)
async def add_domain(application_id: UUID, body: DomainIn, handler: providers.AddDomain) -> DomainOut:
    return DomainOut.from_dto(await handler.handle(body.to_dto(application_id)))


@router.delete("/domains/{domain_id}", tags=["domains"], status_code=204)
async def remove_domain(domain_id: UUID, handler: providers.RemoveDomain) -> None:
    await handler.handle(RemoveDomainCommand(DomainID(domain_id)))


@router.get("/settings/cloudflare", tags=["settings"])
async def cloudflare_status(handler: providers.GetCloudflareStatus) -> CloudflareStatus:
    return CloudflareStatus.from_dto(await handler.handle(GetCloudflareStatusQuery()))


@router.put("/settings/cloudflare", tags=["settings"], status_code=204, dependencies=[Depends(require_admin)])
async def connect_cloudflare(body: CloudflareIn, handler: providers.ConnectCloudflare) -> None:
    await handler.handle(body.to_dto())


@router.delete(
    "/settings/cloudflare", tags=["settings"], status_code=204, dependencies=[Depends(require_admin)]
)
async def disconnect_cloudflare(handler: providers.DisconnectCloudflare) -> None:
    await handler.handle(DisconnectCloudflareCommand())
