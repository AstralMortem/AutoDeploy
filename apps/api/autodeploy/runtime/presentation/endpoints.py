from fastapi import APIRouter, Depends

from autodeploy.identity.presentation.security import current_user
from autodeploy.runtime.core.application.queries import GetServerStatusQuery
from autodeploy.runtime.presentation import providers
from autodeploy.runtime.presentation.schemas import ServerStatus

router = APIRouter(prefix="/infrastructure", tags=["infrastructure"], dependencies=[Depends(current_user)])


@router.get("/server", summary="Load of the server")
async def server(handler: providers.GetServerStatus) -> ServerStatus | None:
    """CPU, memory and disk, as last reported by the worker. Null until it has run once."""
    status = await handler.handle(GetServerStatusQuery())
    return ServerStatus.from_dto(status) if status else None
