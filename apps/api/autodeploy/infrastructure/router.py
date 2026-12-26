from fastapi import APIRouter

from autodeploy.core.db import Db
from autodeploy.identity.auth import CurrentUser
from autodeploy.identity.settings import load
from autodeploy.infrastructure.status import ServerStatus

router = APIRouter(prefix="/infrastructure", tags=["infrastructure"])


@router.get("/server")
async def server(_: CurrentUser, db: Db) -> ServerStatus | None:
    """Last status reported by the worker; empty until it has run once."""
    return await load(db, "server_status", ServerStatus)
