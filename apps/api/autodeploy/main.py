from pathlib import Path
from urllib.parse import urlsplit

import structlog
from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from starlette.middleware.base import RequestResponseEndpoint

from autodeploy.core.config import get_config
from autodeploy.core.db import Db, session_scope
from autodeploy.core.errors import AppError
from autodeploy.core.logging import configure_logging
from autodeploy.deployments.router import router as deployments_router
from autodeploy.github.router import router as github_router
from autodeploy.identity.auth import current_user
from autodeploy.identity.router import router as identity_router
from autodeploy.infrastructure.router import router as infrastructure_router
from autodeploy.networking import verify
from autodeploy.networking.router import router as networking_router
from autodeploy.observability.router import router as observability_router
from autodeploy.operations.models import AuditEntry
from autodeploy.operations.router import admin as operations_admin_router
from autodeploy.operations.router import router as operations_router
from autodeploy.projects.router import router as projects_router
from autodeploy.resources.router import router as resources_router

log = structlog.get_logger("autodeploy.api")
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def create_app() -> FastAPI:
    config = get_config()
    configure_logging(config.log_level)
    app = FastAPI(title="AutoDeploy", docs_url=None, redoc_url=None, openapi_url=None)

    api = APIRouter(prefix="/api/v1")
    for router in (
        identity_router,
        infrastructure_router,
        deployments_router,
        projects_router,
        resources_router,
        github_router,
        networking_router,
        observability_router,
        operations_router,
        operations_admin_router,
    ):
        api.include_router(router)
    app.include_router(api)

    @app.middleware("http")
    async def guard(request: Request, call_next: RequestResponseEndpoint) -> Response:
        origin = request.headers.get("origin")
        if request.method in UNSAFE and origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-origin request refused"}, 403)
        response = await call_next(request)
        if request.method in UNSAFE and (email := getattr(request.state, "email", None)):
            entry = AuditEntry(
                email=email,
                ip=request.client.host if request.client else "unknown",
                method=request.method,
                path=request.url.path[:300],
                status=response.status_code,
            )
            async with session_scope() as session:
                session.add(entry)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.exception_handler(AppError)
    async def app_error(_: Request, error: AppError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, error.status)

    @app.exception_handler(IntegrityError)
    async def integrity_error(_: Request, error: IntegrityError) -> JSONResponse:
        log.warning("integrity error", error=str(error.orig))
        return JSONResponse({"detail": "This conflicts with existing data"}, 409)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # Leave out `input`: it echoes submitted passwords and secrets.
        fields = [
            {"field": ".".join(map(str, e["loc"][1:])), "message": e["msg"].removeprefix("Value error, ")}
            for e in error.errors()
        ]
        detail = "; ".join(f"{f['field']}: {f['message']}" if f["field"] else f["message"] for f in fields)
        return JSONResponse({"detail": detail, "fields": fields}, 422)

    @app.get("/healthz", include_in_schema=False)
    async def healthz(db: Db) -> dict[str, str]:
        await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get(verify.PATH, include_in_schema=False)
    async def well_known() -> PlainTextResponse:
        return PlainTextResponse(verify.fingerprint())

    @app.get("/api/openapi.json", include_in_schema=False, dependencies=[Depends(current_user)])
    async def openapi() -> dict[str, object]:
        return app.openapi()

    @app.get("/api/docs", include_in_schema=False, dependencies=[Depends(current_user)])
    async def docs() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url="/api/openapi.json", title="AutoDeploy API")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> Response:
        return _spa(config.web_dir, path)

    return app


def _spa(root: Path, path: str) -> Response:
    """Built frontend; unknown paths get index.html so client-side routes survive a reload."""
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, 404)
    file = (root / path).resolve()
    if path and file.is_relative_to(root.resolve()) and file.is_file():
        cache = "public, max-age=31536000, immutable" if path.startswith("_nuxt/") else "no-cache"
        return FileResponse(file, headers={"Cache-Control": cache})
    index = root / "index.html"
    if path.startswith("_nuxt/") or not index.is_file():
        return JSONResponse({"detail": "Not found"}, 404)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
