"""The API as tools for AI assistants (Model Context Protocol), at /mcp.

Every tool is a request to our own API with the caller's token, so permissions, validation and the
audit log are the same.
"""

import re

import httpx2
from fastapi import FastAPI
from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.http import StarletteWithLifespan
from fastmcp.server.providers.openapi import MCPType, OpenAPIResource, OpenAPIResourceTemplate, OpenAPITool
from fastmcp.utilities.openapi import HTTPRoute
from mcp_types import ToolAnnotations
from starlette.types import Receive, Scope, Send

from autodeploy.identity.core.application.commands import UseApiTokenCommand
from autodeploy.identity.core.application.exceptions import InvalidApiToken
from autodeploy.identity.core.application.handlers.api_tokens import UseApiTokenCommandHandler
from autodeploy.unit_of_work import SAUnitOfWork

PATH = "/mcp"
INSTRUCTIONS = """AutoDeploy builds and runs applications on one server. A project has environments, an \
environment has applications and resources (databases, caches, queues). Start with projects_list_projects \
to find ids. Deployments run in the background: after deployments_deploy, read \
deployments_get_deployment_log until in_progress is false. Changed settings and variables apply on the next \
deployment."""

# Accounts, platform settings and backups are not here: they are for administrators in the panel.
TAGS = {
    "projects",
    "environments",
    "applications",
    "variables",
    "deployments",
    "resources",
    "infrastructure",
    "domains",
    "observability",
    "github",
}
# Credentials would end up in a chat, a stream never answers, and the rest is for browsers and GitHub.
HIDDEN = re.compile(r"/reveal$|/stream$|/dashboards/preview/|/github/(manifest|app|webhook)$")


class ApiTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            result = await UseApiTokenCommandHandler(SAUnitOfWork()).handle(UseApiTokenCommand(token))
        except InvalidApiToken:
            return None
        return AccessToken(token=token, client_id=str(result.id), scopes=[])


def _choose(route: HTTPRoute, _: MCPType) -> MCPType:
    is_tool = TAGS & set(route.tags) and not HIDDEN.search(route.path)
    return MCPType.TOOL if is_tool else MCPType.EXCLUDE


def _annotate(route: HTTPRoute, tool: OpenAPITool | OpenAPIResource | OpenAPIResourceTemplate) -> None:
    """Clients ask before a tool that changes something."""
    if isinstance(tool, OpenAPITool):
        tool.annotations = ToolAnnotations(
            read_only_hint=route.method == "GET", destructive_hint=route.method in {"DELETE", "PUT"}
        )


def create_mcp_app(app: FastAPI) -> StarletteWithLifespan:
    """Call it after all routes are added. The result has a lifespan that has to run."""

    async def as_caller(scope: Scope, receive: Receive, send: Send) -> None:
        request = get_http_request()
        authorization = request.headers["authorization"].encode()
        headers = [*scope["headers"], (b"authorization", authorization)]
        await app({**scope, "headers": headers, "client": request.scope["client"]}, receive, send)

    transport = httpx2.ASGITransport(app=as_caller, raise_app_exceptions=False)
    server = FastMCP.from_openapi(
        app.openapi(),
        httpx2.AsyncClient(transport=transport, base_url="http://api"),
        name="AutoDeploy",
        instructions=INSTRUCTIONS,
        route_map_fn=_choose,
        mcp_component_fn=_annotate,
        validate_output=False,  # the API validated it already, and schemas of answers fill the context
        forward_client_headers=False,
        auth=ApiTokenVerifier(),
    )
    return server.http_app(path=PATH, stateless_http=True, json_response=True)
