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
from autodeploy.shared.presentation.http.openapi import errors

router = APIRouter(dependencies=[Depends(current_user)])
root_router = APIRouter(include_in_schema=False)


@root_router.get(PATH)
async def well_known(verifier: providers.Verifier) -> PlainTextResponse:
    return PlainTextResponse(verifier.fingerprint())


@router.get(
    "/applications/{application_id}/domains", tags=["domains"], summary="List the domains of an application"
)
async def list_domains(application_id: UUID, handler: providers.ListDomains) -> list[DomainOut]:
    """While `verified` is false, `message` says what is missing."""
    domains = await handler.handle(ListDomainsQuery(ApplicationID(application_id)))
    return [DomainOut.from_dto(domain) for domain in domains]


@router.post(
    "/applications/{application_id}/domains",
    tags=["domains"],
    status_code=201,
    summary="Add a domain",
    responses=errors(
        {400: "The application has no port", 409: "The domain is taken, or no applications domain is set"}
    ),
)
async def add_domain(application_id: UUID, body: DomainIn, handler: providers.AddDomain) -> DomainOut:
    """Without a `hostname` one is generated under the applications domain. DNS is checked every minute,
    and the certificate follows by itself."""
    return DomainOut.from_dto(await handler.handle(body.to_dto(application_id)))


@router.delete("/domains/{domain_id}", tags=["domains"], status_code=204, summary="Remove a domain")
async def remove_domain(domain_id: UUID, handler: providers.RemoveDomain) -> None:
    """Also deletes the DNS record, if AutoDeploy created it at Cloudflare."""
    await handler.handle(RemoveDomainCommand(DomainID(domain_id)))


@router.get("/settings/cloudflare", tags=["settings"], summary="Whether Cloudflare is connected")
async def cloudflare_status(handler: providers.GetCloudflareStatus) -> CloudflareStatus:
    """The token itself is never returned."""
    return CloudflareStatus.from_dto(await handler.handle(GetCloudflareStatusQuery()))


@router.put(
    "/settings/cloudflare",
    tags=["settings"],
    status_code=204,
    dependencies=[Depends(require_admin)],
    summary="Connect Cloudflare",
    responses=errors({502: "Cloudflare refused the token or did not answer"}),
)
async def connect_cloudflare(body: CloudflareIn, handler: providers.ConnectCloudflare) -> None:
    """New domains in its zones then get their DNS record automatically. Administrators only."""
    await handler.handle(body.to_dto())


@router.delete(
    "/settings/cloudflare",
    tags=["settings"],
    status_code=204,
    dependencies=[Depends(require_admin)],
    summary="Disconnect Cloudflare",
)
async def disconnect_cloudflare(handler: providers.DisconnectCloudflare) -> None:
    """Existing DNS records stay. Administrators only."""
    await handler.handle(DisconnectCloudflareCommand())
