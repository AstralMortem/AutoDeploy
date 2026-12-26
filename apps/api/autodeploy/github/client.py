import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
import jwt

from autodeploy.core.config import get_config
from autodeploy.core.crypto import decrypt
from autodeploy.core.db import session_scope
from autodeploy.core.errors import ConflictError, UpstreamError
from autodeploy.github.models import GitHubApp
from autodeploy.identity.settings import load

# Installation tokens live for an hour. Memory only: they are never stored.
_tokens: dict[int, tuple[str, float]] = {}


async def call(method: str, path: str, token: str | None = None, **options: Any) -> Any:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        async with httpx.AsyncClient(base_url=get_config().github_api_url, timeout=20) as http:
            response = await http.request(method, path, headers=headers, **options)
    except httpx.HTTPError as error:
        raise UpstreamError(f"GitHub is not reachable: {type(error).__name__}") from error
    if response.is_error:
        try:
            message = response.json().get("message", "")
        except ValueError:
            message = ""
        raise UpstreamError(f"GitHub answered {response.status_code}: {message}")
    return response.json() if response.content else None


async def app_token() -> str:
    async with session_scope() as session:
        app = await load(session, "github_app", GitHubApp)
    if app is None:
        raise ConflictError("GitHub is not connected yet")
    now = int(time.time())
    claims = {"iat": now - 60, "exp": now + 540, "iss": str(app.id)}
    return jwt.encode(claims, decrypt(app.private_key), algorithm="RS256")


async def installation_token(installation_id: int) -> str:
    token, expires = _tokens.get(installation_id, ("", 0.0))
    if expires < time.time() + 600:
        path = f"/app/installations/{installation_id}/access_tokens"
        token = (await call("POST", path, await app_token()))["token"]
        _tokens[installation_id] = (token, time.time() + 3600)
    return token


async def installations() -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = await call(
        "GET", "/app/installations", await app_token(), params={"per_page": 100}
    )
    return result


async def _pages(path: str, installation_id: int, key: str | None = None) -> AsyncIterator[dict[str, Any]]:
    token = await installation_token(installation_id)
    for page in range(1, 11):  # at most 1000 entries
        data = await call("GET", path, token, params={"per_page": 100, "page": page})
        items = data[key] if key else data
        for item in items:
            yield item
        if len(items) < 100:
            return


async def repositories(installation_id: int) -> list[dict[str, Any]]:
    return [item async for item in _pages("/installation/repositories", installation_id, "repositories")]


async def branches(installation_id: int, repository: str) -> list[str]:
    return [item["name"] async for item in _pages(f"/repos/{repository}/branches", installation_id)]


async def commits(installation_id: int, repository: str, branch: str) -> list[dict[str, Any]]:
    token = await installation_token(installation_id)
    result: list[dict[str, Any]] = await call(
        "GET", f"/repos/{repository}/commits", token, params={"sha": branch, "per_page": 30}
    )
    return result
