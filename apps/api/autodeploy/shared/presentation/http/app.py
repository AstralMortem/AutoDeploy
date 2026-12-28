import re
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from starlette.middleware.base import RequestResponseEndpoint

from autodeploy.shared.infrastructure.db.session import ping
from autodeploy.shared.presentation.http.exceptions import register_exception_handlers
from autodeploy.shared.presentation.http.openapi import add_common_errors

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# Has its own key and ignores cookies, so other origins may write to it: errors from browsers.
CROSS_ORIGIN = re.compile(r"/api/[0-9]+/envelope/")


def _operation_id(route: APIRoute) -> str:
    """Names of MCP tools and of methods in generated clients: deployments_deploy, github_status."""
    return "_".join([*map(str, route.tags[:1]), route.name])


class _App(FastAPI):
    _completed: dict[str, Any] | None = None

    def openapi(self) -> dict[str, Any]:
        schema = super().openapi()  # the same object until a route is added
        if schema is not self._completed:
            add_common_errors(schema)
            self._completed = schema
        return schema


def create_app(
    *,
    api_routers: Sequence[APIRouter],
    root_routers: Sequence[APIRouter] = (),
    error_statuses: Sequence[Mapping[StrEnum, int]] = (),
    description: str = "",
    tags: list[dict[str, Any]] | None = None,
) -> FastAPI:
    """Build the application from module parts. Which modules exist is up to autodeploy/main.py."""
    app = _App(
        title="AutoDeploy",
        description=description,
        openapi_tags=tags,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        generate_unique_id_function=_operation_id,
    )
    api = APIRouter(prefix="/api/v1")
    for router in api_routers:
        api.include_router(router)
    app.include_router(api)
    for router in root_routers:
        app.include_router(router)
    register_exception_handlers(app, *error_statuses)

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        await ping()
        return {"status": "ok"}

    return app


async def guard(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Middleware: refuse cross-origin writes, and set the security headers."""
    origin = request.headers.get("origin")
    is_foreign = origin and urlsplit(origin).netloc != request.headers.get("host")
    if request.method in UNSAFE and is_foreign and not CROSS_ORIGIN.fullmatch(request.url.path):
        return JSONResponse({"detail": "Cross-origin request refused"}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def spa(root: Path, path: str) -> Response:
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
