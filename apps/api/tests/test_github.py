import hashlib
import hmac
import json
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from autodeploy.deployments.infrastructure.orm import DeploymentORM
from autodeploy.github.infrastructure.client import get_github
from autodeploy.github.infrastructure.orm import GitHubInstallationORM
from autodeploy.github.presentation.jobs import sweep
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.settings import ServicesStatus, ServiceStatus
from autodeploy.resources.infrastructure.providers import get_providers
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.db.settings import SASettingsStore
from autodeploy.shared.infrastructure.jobs import SAJobQueue
from tests.helpers import drain, make_app

SECRET = "hook-secret"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
).decode()


class FakeProvider:
    async def provision(self, identifier: str, password: str) -> None: ...
    async def remove(self, identifier: str) -> None: ...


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
        if path.endswith(("/deployments", "/check-runs")):
            return {"id": 99}
        return None


@pytest.fixture
async def fake(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    """A connected GitHub App with one installation."""
    fake = FakeGitHub()
    monkeypatch.setattr(get_github(), "call", fake.call)
    monkeypatch.setattr(get_github(), "_tokens", {})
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
        deployment = (await session.scalars(select(DeploymentORM.id))).one()
        await SAJobQueue(session).enqueue("github.report", {"deployment_id": str(deployment)})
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
        assert await session.get(GitHubInstallationORM, 42) is None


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


def pull(action: str = "opened", number: int = 12, head: str = "acme/shop", **changes: Any) -> dict[str, Any]:
    return {
        "action": action,
        "number": number,
        "pull_request": {
            "title": "Add checkout",
            "head": {"ref": "feature", "sha": "b" * 40, "repo": {"full_name": head}},
            "base": {"ref": "main"},
            **changes,
        },
        "repository": {"full_name": "acme/shop"},
        "sender": {"login": "dev"},
    }


GITHUB = {"source": "github", "image": None, "installation_id": 42, "repository": "acme/shop"}


async def previews(client: httpx.AsyncClient, app: dict[str, Any]) -> list[dict[str, Any]]:
    project = (await client.get(f"/api/v1/projects/{app['environment']['project']['id']}")).json()
    return [item for item in project["environments"] if item["preview_number"]]


async def test_preview_lifecycle(
    client: httpx.AsyncClient, fake: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "autodeploy.resources.presentation.jobs.get_providers",
        lambda: {ResourceKind.POSTGRES: FakeProvider()},
    )
    async with session_scope() as session:
        kinds = {kind: ServiceStatus(installed=True, healthy=True) for kind in get_providers()}
        await SASettingsStore(session).put(ServicesStatus(services=kinds))
    app = await make_app(client, **GITHUB, branch="main")
    environment = app["environment"]["id"]
    other = {"name": "cache-ui", "image": "nginx:alpine", "port": 80}
    await client.post(f"/api/v1/environments/{environment}/applications", json=other)
    resource = await client.post(
        f"/api/v1/environments/{environment}/resources", json={"name": "main", "kind": "postgres"}
    )
    assert resource.status_code == 202, resource.text
    link = {"resource_id": resource.json()["id"]}
    assert (await client.post(f"/api/v1/applications/{app['id']}/links", json=link)).status_code == 201
    variables = [{"name": "TOKEN", "value": "x-secret", "is_secret": True}]
    await client.put(f"/api/v1/applications/{app['id']}/variables", json=variables)

    # Off by default, and never for forks.
    await send(client, "pull_request", pull(), delivery="p0")
    await drain()
    assert await previews(client, app) == []
    assert (
        await client.patch(f"/api/v1/environments/{environment}", json={"previews_enabled": True})
    ).status_code == 204
    await send(client, "pull_request", pull("synchronize"), delivery="p1")
    await drain()
    await send(client, "pull_request", pull(number=13, head="stranger/shop"), delivery="p2")
    await send(client, "pull_request", pull(number=14, base={"ref": "develop"}), delivery="p3")
    await drain()
    assert [item["preview_number"] for item in await previews(client, app)] == [12]

    (preview,) = await previews(client, app)
    assert preview["name"] == "pr-12-shop"
    copies = {item["name"]: item["id"] for item in preview["applications"]}
    assert copies.keys() == {"web", "cache-ui"}
    copy = (await client.get(f"/api/v1/applications/{copies['web']}")).json()
    assert (copy["branch"], copy["auto_deploy"]) == ("feature", False)
    links = (await client.get(f"/api/v1/applications/{copies['web']}/links")).json()
    assert "DATABASE_URL" in links[0]["variables"]
    own = (await client.get("/api/v1/resources", params={"environment_id": preview["id"]})).json()
    assert own[0]["name"] == "main"
    assert links[0]["resource_id"] == own[0]["id"] != resource.json()["id"]
    copied = (await client.get(f"/api/v1/applications/{copies['web']}/variables")).json()
    assert copied[0]["name"] == "TOKEN"
    assert (await client.delete(f"/api/v1/environments/{environment}")).status_code == 409

    # A new commit deploys only the applications built from this repository.
    before = len((await client.get("/api/v1/deployments")).json())
    changed = pull("synchronize")
    changed["pull_request"]["head"]["sha"] = "c" * 40
    await send(client, "pull_request", changed, delivery="p4")
    await drain()
    deployments = (await client.get("/api/v1/deployments")).json()
    assert len(deployments) == before + 1
    assert (deployments[0]["commit_sha"], deployments[0]["trigger"]) == ("c" * 40, "pull_request")

    await send(client, "pull_request", pull("closed"), delivery="p5")
    await drain()
    for _ in range(3):  # applications, resources, environment
        await sweep()
        await drain()
    assert await previews(client, app) == []
    assert (await client.get(f"/api/v1/applications/{app['id']}")).status_code == 200
    assert len((await client.get("/api/v1/resources", params={"environment_id": environment})).json()) == 1


async def test_watch_paths(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    await make_app(client, **GITHUB, branch="main", watch_paths=["apps/api/**", "*.lock"])

    async def deployments_after(delivery: str, files: list[str], **changes: Any) -> int:
        commit = {"added": [], "removed": [], "modified": files}
        await send(client, "push", push(commits=[commit], **changes), delivery=delivery)
        await drain()
        return len((await client.get("/api/v1/deployments")).json())

    assert await deployments_after("w1", ["apps/web/index.ts", "docs/uv.lock"]) == 0
    assert await deployments_after("w2", ["README.md", "apps/api/src/main.py"]) == 1
    assert await deployments_after("w3", ["uv.lock"]) == 2
    assert await deployments_after("w4", ["README.md"], forced=True) == 3  # the list is not reliable


async def test_check_runs(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    await make_app(client, **GITHUB, branch="main")
    await send(client, "push", push())
    await drain()
    async with session_scope() as session:
        deployment_id = await session.scalar(select(DeploymentORM.id))
        await SAJobQueue(session).enqueue("github.report", {"deployment_id": str(deployment_id)})
    await drain()
    checks = [(method, body) for method, path, body in fake.calls if "/check-runs" in path]
    assert [method for method, _ in checks][:1] == ["POST"]
    assert checks[0][1]["head_sha"] == "a" * 40
    assert checks[-1][0] == "PATCH"
    assert checks[-1][1]["conclusion"] == "failure"
