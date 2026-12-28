"""API tokens, and the MCP server that uses them."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import httpx
import httpx2
import pytest
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from autodeploy.shared.core.domain import clock
from tests.helpers import make_app

MCP_HEADERS = {"accept": "application/json, text/event-stream"}


async def new_token(client: httpx.AsyncClient, **options: Any) -> dict[str, str]:
    """Headers for a new token of the signed-in user."""
    response = await client.post("/api/v1/tokens", json={"name": "ci", "read_only": False, **options})
    assert response.status_code == 201, response.text
    return {"authorization": f"Bearer {response.json()['token']}"}


@asynccontextmanager
async def mcp_client(client: httpx.AsyncClient, headers: dict[str, str]) -> AsyncIterator[Client[Any]]:
    app = client._transport.app  # type: ignore[attr-defined]

    def factory(**options: Any) -> httpx2.AsyncClient:
        transport = httpx2.ASGITransport(app=app, client=("203.0.113.7", 1))
        return httpx2.AsyncClient(transport=transport, **options)

    async with app.router.lifespan_context(app):
        transport = StreamableHttpTransport(
            "http://panel.test/mcp", headers=headers, httpx_client_factory=factory
        )
        async with Client(transport) as mcp:
            yield mcp


async def test_token_acts_as_its_owner_until_deleted(client: httpx.AsyncClient) -> None:
    headers = await new_token(client)
    (listed,) = (await client.get("/api/v1/tokens")).json()
    assert listed["name"] == "ci" and listed["last_used_at"] is None
    assert "token" not in listed and "token_hash" not in listed

    cookies = dict(client.cookies)
    client.cookies.clear()
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["email"] == "admin@example.com"
    created = await client.post("/api/v1/projects", json={"name": "from ci"}, headers=headers)
    assert created.status_code == 201

    client.cookies.update(cookies)
    assert (await client.get("/api/v1/tokens")).json()[0]["last_used_at"]
    audit = (await client.get("/api/v1/audit")).json()
    assert "admin@example.com (token ci)" in {entry["email"] for entry in audit}
    assert (await client.delete(f"/api/v1/tokens/{listed['id']}")).status_code == 204
    # A bad token is refused even next to a valid cookie.
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401


async def test_read_only_token_changes_nothing(client: httpx.AsyncClient) -> None:
    headers = await new_token(client, read_only=True)
    client.cookies.clear()
    assert (await client.get("/api/v1/projects", headers=headers)).status_code == 200
    response = await client.post("/api/v1/projects", json={"name": "x"}, headers=headers)
    assert (response.status_code, response.json()["code"]) == (403, "read_only_api_token")


async def test_expired_token_is_refused(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    headers = await new_token(client, expires_in_days=30)
    client.cookies.clear()
    assert (await client.get("/api/v1/projects", headers=headers)).status_code == 200
    later = clock.now() + timedelta(days=31)
    monkeypatch.setattr(clock, "now", lambda: later)
    assert (await client.get("/api/v1/projects", headers=headers)).status_code == 401


async def test_token_cannot_make_access_that_outlives_it(client: httpx.AsyncClient) -> None:
    headers = await new_token(client)
    client.cookies.clear()
    user = {"email": "new@example.com", "password": "another long one", "role": "admin"}
    assert (await client.post("/api/v1/tokens", json={"name": "b"}, headers=headers)).status_code == 401
    assert (await client.post("/api/v1/users", json=user, headers=headers)).status_code == 401
    assert (await client.get("/api/v1/users", headers=headers)).status_code == 200


async def test_tokens_are_private_and_follow_the_role(client: httpx.AsyncClient) -> None:
    await new_token(client)
    token_id = (await client.get("/api/v1/tokens")).json()[0]["id"]
    member = {"email": "m@example.com", "password": "another long one", "role": "member"}
    user_id = (await client.post("/api/v1/users", json=member)).json()["id"]
    admin_cookies = dict(client.cookies)

    await client.post("/api/v1/auth/login", json=member)
    assert (await client.get("/api/v1/tokens")).json() == []
    assert (await client.delete(f"/api/v1/tokens/{token_id}")).status_code == 404
    headers = await new_token(client)
    assert (await client.get("/api/v1/audit", headers=headers)).status_code == 403

    client.cookies.clear()
    client.cookies.update(admin_cookies)
    await client.delete(f"/api/v1/users/{user_id}")
    assert (await client.get("/api/v1/projects", headers=headers)).status_code == 401


async def test_mcp_needs_a_token(client: httpx.AsyncClient) -> None:
    app = client._transport.app  # type: ignore[attr-defined]
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    async with app.router.lifespan_context(app):
        # The cookie of a signed-in browser is not enough either.
        for headers in (MCP_HEADERS, {**MCP_HEADERS, "authorization": "Bearer ad_guess"}):
            assert (await client.post("/mcp", json=body, headers=headers)).status_code == 401


async def test_mcp_tools(client: httpx.AsyncClient) -> None:
    headers = await new_token(client)
    async with mcp_client(client, headers) as mcp:
        tools = {tool.name: tool for tool in await mcp.list_tools()}
    assert {"projects_list_projects", "deployments_deploy", "deployments_get_deployment_log"} <= set(tools)
    assert not [name for name in tools if name.startswith(("auth", "users", "tokens", "settings", "setup"))]
    hidden = {"resources_reveal", "deployments_stream", "github_webhook", "github_manifest", "github_finish"}
    assert not hidden & set(tools)


async def test_mcp_calls_the_api_as_the_caller(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    headers = await new_token(client)
    target = {"application_id": app["id"]}
    async with mcp_client(client, headers) as mcp:
        projects = (await mcp.call_tool("projects_list_projects", {})).structured_content["result"]
        assert projects[0]["environments"][0]["applications"][0]["id"] == app["id"]
        await mcp.call_tool("applications_update_application", {**target, "body": {"memory_mb": 128}})
        await mcp.call_tool("variables_replace_variables", {**target, "body": [{"name": "A", "value": "1"}]})
        deployment = (await mcp.call_tool("deployments_deploy", target)).structured_content
        log = await mcp.call_tool("deployments_get_deployment_log", {"deployment_id": deployment["id"]})
        assert log.structured_content["in_progress"] is True
        with pytest.raises(ToolError, match="not found"):
            await mcp.call_tool("projects_get_project", {"project_id": app["id"]})
    assert (await client.get(f"/api/v1/applications/{app['id']}")).json()["memory_mb"] == 128
    assert (await client.get(f"/api/v1/applications/{app['id']}/variables")).json()[0]["name"] == "A"
    entry = (await client.get("/api/v1/audit")).json()[0]
    assert (entry["email"], entry["ip"]) == ("admin@example.com (token ci)", "203.0.113.7")


async def test_mcp_respects_read_only(client: httpx.AsyncClient) -> None:
    async with mcp_client(client, await new_token(client, read_only=True)) as mcp:
        with pytest.raises(ToolError, match="read-only"):
            await mcp.call_tool("projects_create_project", {"name": "x"})
