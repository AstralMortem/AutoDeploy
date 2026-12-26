import hashlib
import hmac
import json
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from autodeploy.core.db import session_scope
from autodeploy.core.jobs import enqueue
from autodeploy.deployments.models import Deployment
from autodeploy.github import client as github
from autodeploy.github.models import GitHubInstallation
from tests.helpers import drain, make_app

SECRET = "hook-secret"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
).decode()


class FakeGitHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []

    async def call(self, method: str, path: str, token: str | None = None, **options: Any) -> Any:
        self.calls.append((method, path, options.get("json")))
        if path.startswith("/app-manifests/"):
            names = {"slug": "ad", "name": "AD", "html_url": "https://github.com/apps/ad"}
            return {"id": 7, "pem": PEM, "webhook_secret": SECRET, **names}
        if path == "/app/installations":
            assert token
            assert jwt.decode(token, KEY.public_key(), algorithms=["RS256"])["iss"] == "7"
            return [{"id": 42, "account": {"login": "acme"}, "suspended_at": None}]
        if path.endswith("/access_tokens"):
            return {"token": "ghs_short"}
        if path == "/installation/repositories":
            page = options["params"]["page"]
            count = 100 if page == 1 else 1
            names = [f"acme/r{page}-{i}" for i in range(count)]
            return {
                "repositories": [{"full_name": n, "private": True, "default_branch": "main"} for n in names]
            }
        if path.endswith("/deployments"):
            return {"id": 99}
        return None


@pytest.fixture
async def fake(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    """A connected GitHub App with one installation."""
    fake = FakeGitHub()
    monkeypatch.setattr(github, "call", fake.call)
    monkeypatch.setattr(github, "_tokens", {})
    settings = {"platform_name": "AD", "platform_domain": "panel.test"}
    await client.put("/api/v1/settings", json=settings)
    start = (await client.post("/api/v1/github/manifest")).json()
    state = start["url"].split("state=")[1]
    assert (await client.post("/api/v1/github/app", json={"code": "c", "state": "forged"})).status_code == 403
    assert (await client.post("/api/v1/github/app", json={"code": "c", "state": state})).status_code == 204
    # The state works once.
    assert (await client.post("/api/v1/github/app", json={"code": "c", "state": state})).status_code == 403
    assert (await client.post("/api/v1/github/sync")).status_code == 204
    return fake


async def send(
    client: httpx.AsyncClient, event: str, payload: dict[str, Any], delivery: str = "d1", secret: str = SECRET
) -> httpx.Response:
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": delivery,
        "X-Hub-Signature-256": signature,
    }
    return await client.post("/api/v1/github/webhook", content=body, headers=headers)


def push(branch: str = "main", **changes: Any) -> dict[str, Any]:
    return {
        "ref": f"refs/heads/{branch}",
        "after": "a" * 40,
        "deleted": False,
        "head_commit": {"message": "Fix checkout"},
        "repository": {"full_name": "acme/shop"},
        "sender": {"login": "dev"},
        **changes,
    }


async def test_connection_hides_secrets(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    response = await client.get("/api/v1/github")
    assert response.json()["installations"] == [{"id": 42, "account": "acme", "suspended": False}]
    assert SECRET not in response.text and "PRIVATE KEY" not in response.text
    assert len((await client.get("/api/v1/github/repositories")).json()) == 101  # follows pages
    tokens = [path for _, path, _ in fake.calls if path.endswith("access_tokens")]
    assert len(tokens) == 1  # cached


async def test_manifest_needs_a_domain(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/v1/github/manifest")).status_code == 409


async def test_push_deploys_matching_apps_once(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    source = {"source": "github", "image": None, "installation_id": 42, "repository": "acme/shop"}
    app = await make_app(client, **source, branch="main")
    await make_app(client, **source, branch="develop")
    await make_app(client, **source, branch="main", auto_deploy=False)

    assert (await send(client, "push", push(), secret="wrong")).status_code == 401
    assert (await send(client, "push", push())).json() == {"accepted": True}
    assert (await send(client, "push", push())).json() == {"accepted": False}  # redelivery
    await send(client, "push", push(ref="refs/tags/v1"), delivery="d2")
    await send(client, "push", push(deleted=True, head_commit=None), delivery="d3")
    await drain()

    deployments = (await client.get("/api/v1/deployments")).json()
    assert len(deployments) == 1
    assert deployments[0]["application"]["id"] == app["id"]
    assert deployments[0]["commit_sha"] == "a" * 40
    assert deployments[0]["created_by"] == "dev"
    # The failure was reported to GitHub.
    statuses = [body for _, path, body in fake.calls if path.endswith("/deployments/99/statuses")]
    assert statuses[-1]["state"] == "failure"
    assert statuses[-1]["log_url"].startswith("https://panel.test/deployments/")


async def test_reports_reuse_the_github_deployment(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    source = {"source": "github", "image": None, "installation_id": 42, "repository": "acme/shop"}
    await make_app(client, **source, branch="main")
    await send(client, "push", push())
    await drain()
    async with session_scope() as session:
        deployment = (await session.scalars(Deployment.__table__.select())).one()
        await enqueue(session, "github.report", {"deployment_id": str(deployment)})
    await drain()
    created = [path for _, path, _ in fake.calls if path == "/repos/acme/shop/deployments"]
    assert len(created) == 1


async def test_installation_and_rename_events(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    source = {"source": "github", "image": None, "installation_id": 42, "repository": "acme/shop"}
    app = await make_app(client, **source, branch="main")
    rename = {
        "action": "renamed",
        "changes": {"repository": {"name": {"from": "shop"}}},
        "repository": {"full_name": "acme/store", "owner": {"login": "acme"}},
    }
    await send(client, "repository", rename)
    installation = {"id": 42, "account": {"login": "acme"}}
    await send(client, "installation", {"action": "deleted", "installation": installation}, delivery="d2")
    await drain()
    assert (await client.get(f"/api/v1/applications/{app['id']}")).json()["repository"] == "acme/store"
    async with session_scope() as session:
        assert await session.get(GitHubInstallation, 42) is None


@pytest.mark.parametrize(
    "bad",
    [
        {"source": "github", "repository": "acme/shop", "branch": "main"},
        {"source": "git", "git_url": "https://user:token@host/x.git", "branch": "main"},
        {"source": "git", "git_url": "file:///etc", "branch": "main"},
        {"source": "git", "git_url": "https://host/x.git", "branch": "--upload-pack=x"},
    ],
)
async def test_bad_sources(client: httpx.AsyncClient, bad: dict[str, Any]) -> None:
    app = await make_app(client)
    url = f"/api/v1/environments/{app['environment']['id']}/applications"
    assert (await client.post(url, json={"name": "bad", **bad})).status_code == 422
