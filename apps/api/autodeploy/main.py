"""Composition of the API process."""

from pathlib import Path

from fastapi import Depends, FastAPI, Response
from fastapi.responses import FileResponse
from starlette.routing import Route

import autodeploy.models  # noqa: F401  # foreign keys need every table
from autodeploy.access import authorize, check_routes
from autodeploy.deployments.presentation import endpoints as deployments
from autodeploy.deployments.presentation.errors import ERROR_STATUS as DEPLOYMENT_ERRORS
from autodeploy.github.presentation import endpoints as github
from autodeploy.github.presentation.errors import ERROR_STATUS as GITHUB_ERRORS
from autodeploy.identity.presentation import endpoints as identity
from autodeploy.identity.presentation.errors import ERROR_STATUS as IDENTITY_ERRORS
from autodeploy.identity.presentation.security import current_user
from autodeploy.mcp import PATH as MCP_PATH
from autodeploy.mcp import create_mcp_app
from autodeploy.networking.presentation import endpoints as networking
from autodeploy.networking.presentation.errors import ERROR_STATUS as NETWORKING_ERRORS
from autodeploy.observability.presentation import endpoints as observability
from autodeploy.observability.presentation import intake
from autodeploy.observability.presentation.errors import ERROR_STATUS as OBSERVABILITY_ERRORS
from autodeploy.openapi import DESCRIPTION, TAGS
from autodeploy.operations.presentation import endpoints as operations
from autodeploy.operations.presentation.audit import audit
from autodeploy.operations.presentation.errors import ERROR_STATUS as OPERATIONS_ERRORS
from autodeploy.projects.presentation import endpoints as projects
from autodeploy.projects.presentation.errors import ERROR_STATUS as PROJECT_ERRORS
from autodeploy.resources.presentation import endpoints as resources
from autodeploy.resources.presentation.errors import ERROR_STATUS as RESOURCE_ERRORS
from autodeploy.runtime.presentation import endpoints as runtime
from autodeploy.runtime.presentation.errors import ERROR_STATUS as RUNTIME_ERRORS
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.logging import configure_logging
from autodeploy.shared.presentation.http.app import create_app as create_base_app
from autodeploy.shared.presentation.http.app import guard, spa

SWAGGER = Path(__file__).parent / "shared/presentation/http/swagger.html"


def create_app() -> FastAPI:
    config = get_config()
    configure_logging(config.log_level)
    app = create_base_app(
        description=DESCRIPTION,
        tags=TAGS,
        api_routers=[
            identity.router,
            runtime.router,
            deployments.router,
            projects.router,
            resources.router,
            github.router,
            github.catalog_router,
            networking.router,
            observability.router,
            operations.router,
            operations.admin,
        ],
        root_routers=[networking.root_router, intake.router],
        error_statuses=[
            IDENTITY_ERRORS,
            RUNTIME_ERRORS,
            DEPLOYMENT_ERRORS,
            PROJECT_ERRORS,
            RESOURCE_ERRORS,
            GITHUB_ERRORS,
            NETWORKING_ERRORS,
            OBSERVABILITY_ERRORS,
            OPERATIONS_ERRORS,
        ],
    )
    app.state.authorize = authorize
    app.middleware("http")(audit)
    app.middleware("http")(guard)  # added last, so it runs first: refused requests never reach the audit

    @app.get("/api/openapi.json", include_in_schema=False, dependencies=[Depends(current_user)])
    async def openapi() -> dict[str, object]:
        return app.openapi()

    # Without a login, for people who have only an API token: the page asks for it to get the schema.
    @app.get("/api/docs", include_in_schema=False)
    async def docs() -> FileResponse:
        return FileResponse(SWAGGER, headers={"Cache-Control": "no-cache"})

    check_routes(app.routes)
    mcp = create_mcp_app(app)
    app.router.routes.append(Route(MCP_PATH, mcp))  # a Mount would redirect /mcp to /mcp/
    app.router.lifespan_context = mcp.lifespan

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str) -> Response:
        return spa(config.web_dir, path)

    return app
