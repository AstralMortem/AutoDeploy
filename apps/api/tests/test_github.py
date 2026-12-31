import base64
import hashlib
import hmac
import json
import re
from pathlib import Path
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from autodeploy.deployments.infrastructure.orm import DeploymentORM
from autodeploy.github.core.application.exceptions import GitHubNotFound
from autodeploy.github.infrastructure.client import get_github
from autodeploy.github.infrastructure.orm import GitHubInstallationORM
from autodeploy.github.presentation.jobs import sweep
from autodeploy.resources.core.domain.enums import ResourceKind
from autodeploy.resources.core.domain.settings import ServicesStatus, ServiceStatus
from autodeploy.resources.infrastructure.providers import get_providers
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.db.settings import SASettingsStore
from autodeploy.shared.infrastructure.jobs import SAJobQueue
from tests.conftest import ADMIN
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
        self.blueprint: str | None = None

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
        if path.endswith("/contents/autodeploy.yaml"):
            if self.blueprint is None:
                raise GitHubNotFound("GitHub answered 404: Not Found")
            assert options["params"] == {"ref": "main"}
            return {"content": base64.encodebytes(self.blueprint.encode()).decode()}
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
    client: httpx.AsyncClient, fake: FakeGitHub, installed: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "autodeploy.resources.presentation.jobs.get_providers",
        lambda: {ResourceKind.POSTGRES: FakeProvider()},
    )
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


REF = {"installation_id": 42, "repository": "acme/shop", "branch": "main"}


@pytest.fixture
async def installed() -> None:
    """The shared services are there."""
    async with session_scope() as session:
        kinds = {kind: ServiceStatus(installed=True, healthy=True) for kind in get_providers()}
        await SASettingsStore(session).put(ServicesStatus(services=kinds))


async def test_project_from_blueprint(client: httpx.AsyncClient, fake: FakeGitHub, installed: None) -> None:
    assert (await client.get("/api/v1/github/blueprint", params=REF)).status_code == 404
    # The example in the documentation, so that it stays correct.
    guide = (Path(__file__).parents[3] / "docs/autodeploy-yaml.md").read_text()
    example = re.search(r"```yaml\n(.*?)```", guide, re.DOTALL)
    assert example
    fake.blueprint = example[1]
    found = (await client.get("/api/v1/github/blueprint", params=REF)).json()
    assert found["services"] == {"db": "postgres", "cache": "redis"}
    assert [item["name"] for item in found["applications"]] == ["api", "worker"]
    assert found["secrets"] == ["SECRET_KEY"]

    body = {**REF, "name": "shop"}
    refused = await client.post("/api/v1/github/projects", json=body)
    assert refused.status_code == 400 and "SECRET_KEY" in refused.text
    created = await client.post("/api/v1/github/projects", json={**body, "secrets": {"SECRET_KEY": "s3cret"}})
    assert created.status_code == 201, created.text

    project = (await client.get(f"/api/v1/projects/{created.json()['id']}")).json()
    (environment,) = project["environments"]
    apps = {item["name"]: f"/api/v1/applications/{item['id']}" for item in environment["applications"]}
    api, worker = [(await client.get(apps[name])).json() for name in ("api", "worker")]
    assert (api["source"], api["repository"], api["branch"]) == ("github", "acme/shop", "main")
    assert (api["port"], api["health_path"], worker["port"]) == (8000, "/health", None)
    links = (await client.get(f"{apps['api']}/links")).json()
    assert {item["resource_name"] for item in links} == {"db", "cache"}
    variables = {item["name"]: item for item in (await client.get(f"{apps['worker']}/variables")).json()}
    assert variables["LOG_LEVEL"]["value"] == "info"
    assert variables["SECRET_KEY"]["is_secret"] and variables["SECRET_KEY"]["value"] is None
    domains = (await client.get(f"{apps['api']}/domains")).json()
    assert [item["hostname"] for item in domains] == ["api.example.com"]
    deployments = (await client.get("/api/v1/deployments")).json()
    assert {item["application"]["name"] for item in deployments} == {"api", "worker"}

    # The domain is taken now, so a second project must not be created halfway.
    again = {**body, "name": "shop 2", "secrets": {"SECRET_KEY": "x"}}
    assert (await client.post("/api/v1/github/projects", json=again)).status_code == 409
    assert len((await client.get("/api/v1/projects")).json()) == 1
    assert len((await client.get("/api/v1/resources")).json()) == 2


async def test_blueprint_of_a_public_repository(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a GitHub App, and never with its access."""

    async def call(method: str, path: str, token: str | None = None, **options: Any) -> Any:
        assert (method, token, options["params"]) == ("GET", None, {"ref": "HEAD"})
        if path != "/repos/someone/shop/contents/autodeploy.yaml":
            raise GitHubNotFound("GitHub answered 404: Not Found")
        return {
            "content": base64.b64encode(b"applications: {web: {port: 80}, cache: {image: redis}}").decode()
        }

    monkeypatch.setattr(get_github(), "call", call)
    ref = {"repository": "someone/shop", "branch": "HEAD"}
    found = await client.get("/api/v1/github/blueprint", params=ref)
    assert [item["name"] for item in found.json()["applications"]] == ["web", "cache"], found.text
    hidden = await client.get("/api/v1/github/blueprint", params={**ref, "repository": "someone/private"})
    assert hidden.status_code == 404
    created = await client.post("/api/v1/github/projects", json={**ref, "name": "shop"})
    assert created.status_code == 201, created.text
    project = (await client.get(f"/api/v1/projects/{created.json()['id']}")).json()
    ids = {item["name"]: item["id"] for item in project["environments"][0]["applications"]}
    web = (await client.get(f"/api/v1/applications/{ids['web']}")).json()
    assert (web["source"], web["git_url"], web["branch"], web["repository"]) == (
        *("git", "https://github.com/someone/shop.git", "HEAD"),
        None,
    )
    assert (await client.get(f"/api/v1/applications/{ids['cache']}")).json()["source"] == "image"


async def test_static_site_in_blueprint(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    fake.blueprint = "applications: {web: {build_strategy: static, domains: [www.example.com]}}"
    found = (await client.get("/api/v1/github/blueprint", params=REF)).json()
    assert found["applications"][0]["port"] == 80


async def test_blueprint_values_stay_as_written(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    fake.blueprint = (
        "applications: {web: {image: 'nginx:alpine', port: 80, variables: {A: 1.10, B: yes, C: 2024-01-01}}}"
    )
    created = await client.post("/api/v1/github/projects", json={**REF, "name": "web"})
    assert created.status_code == 201, created.text
    project = (await client.get(f"/api/v1/projects/{created.json()['id']}")).json()
    app = project["environments"][0]["applications"][0]["id"]
    rows = (await client.get(f"/api/v1/applications/{app}/variables")).json()
    assert [row["value"] for row in rows] == ["1.10", "yes", "2024-01-01"]
    assert (await client.get(f"/api/v1/applications/{app}")).json()["source"] == "image"


WEB = "applications: {web: {image: 'nginx:alpine', port: 80}}"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("# nothing yet", "valid dictionary"),
        ("applications: [", "not valid YAML"),
        ("[" * 50_000, "not valid YAML"),
        ("a: 1\n" * 20_000, "larger than"),
        ("applications: {}", "at least 1"),
        ("applications: {web: {prot: 80}}", "applications.web.prot"),
        ("applications: {postgres: {port: 80}}", "reserved"),
        ("applications: {web: {port: http}}", "applications.web.port"),
        ("applications: {web: {repository: evil/x}}", "cannot be set here"),
        ("applications: {web: {services: [db]}}", "not under services"),
        ("services: {db: oracle}\napplications: {web: {}}", "services.db"),
        ("applications: {web: {health_path: /health}}", "needs a port"),
        ("applications: {web: {domains: [a.example.com]}}", "domains need a port"),
        ("applications: {web: {variables: {A: b}, secrets: [A]}}", "either a variable or a secret"),
        (f"{WEB}\ndashboards: {{D: {{panels: [{{title: A, knd: stat}}]}}}}", "dashboards.D.panels.0.knd"),
        (f"{WEB}\ndashboards: {{D: {{panels: [{{title: A}}]}}}}", "dashboards.D: A: add a query"),
        (f"{WEB}\ndashboards: {{D: {{variables: [{{name: project, title: P, field: x}}]}}}}", "$project is"),
        (f"{WEB}\nalerts: {{A: {{expression: up}}}}", "alerts.A.threshold"),
    ],
)
async def test_bad_blueprints(client: httpx.AsyncClient, fake: FakeGitHub, text: str, problem: str) -> None:
    fake.blueprint = text
    for response in (
        await client.get("/api/v1/github/blueprint", params=REF),
        await client.post("/api/v1/github/projects", json={**REF, "name": "x"}),
    ):
        assert response.status_code == 400, response.text
        assert problem in response.json()["detail"]
    assert (await client.get("/api/v1/projects")).json() == []


async def test_apply_changed_blueprint(client: httpx.AsyncClient, fake: FakeGitHub, installed: None) -> None:
    fake.blueprint = """
services: {db: postgres}
applications:
  api:
    port: 8000
    memory_mb: 256
    services: [db]
    variables: {LOG_LEVEL: info}
    secrets: [SECRET_KEY]
"""
    body = {**REF, "secrets": {"SECRET_KEY": "s3cret"}}
    created = await client.post("/api/v1/github/projects", json={**body, "name": "shop"})
    project = f"/api/v1/projects/{created.json()['id']}"
    environment = (await client.get(project)).json()["environments"][0]
    url = f"/api/v1/github/environments/{environment['id']}/blueprint"
    api = f"/api/v1/applications/{environment['applications'][0]['id']}"
    (db,) = (await client.get("/api/v1/resources")).json()
    # By hand, and not in the file: must survive.
    manual = {"name": "manual", "image": "nginx:alpine", "port": 80}
    await client.post(f"/api/v1/environments/{environment['id']}/applications", json=manual)
    await client.post(f"{api}/variables/import", json={"text": "EXTRA=1", "is_secret": False})
    await client.patch(api, json={"memory_mb": 1024})

    fake.blueprint = """
services: {db: postgres, cache: redis}
applications:
  api:
    port: 9000
    services:
      - {name: db, scheme: postgresql+asyncpg}
      - {name: db, variable: SYNC_URL}
      - cache
    variables: {LOG_LEVEL: debug}
    secrets: [SECRET_KEY]
    domains: [api.example.com]
  worker:
    services: [db]
    secrets: [SECRET_KEY, OTHER_KEY]
"""
    found = (await client.get(url, params=REF)).json()
    assert found["secrets"] == ["SECRET_KEY", "OTHER_KEY"]  # the new worker has neither
    assert found["unmentioned"] == ["manual"]
    before = len((await client.get("/api/v1/deployments")).json())
    assert (await client.post(url, json=REF)).status_code == 400
    assert len((await client.get("/api/v1/resources")).json()) == 1

    body["secrets"]["OTHER_KEY"] = "x"
    for _ in range(2):  # applying it again changes nothing
        response = await client.post(url, json=body)
        assert response.status_code == 202, response.text
        apps = (await client.get(project)).json()["environments"][0]["applications"]
        assert {item["name"] for item in apps} == {"api", "manual", "worker"}
        config = (await client.get(api)).json()
        assert (config["port"], config["memory_mb"]) == (9000, 512)  # the file wins, also with its defaults
        resources = {item["name"]: item for item in (await client.get("/api/v1/resources")).json()}
        assert resources.keys() == {"db", "cache"} and resources["db"]["id"] == db["id"]  # keeps its data
        variables = {row["name"]: row["value"] for row in (await client.get(f"{api}/variables")).json()}
        assert variables == {"EXTRA": "1", "LOG_LEVEL": "debug", "SECRET_KEY": None}
        links = [name for item in (await client.get(f"{api}/links")).json() for name in item["variables"]]
        assert sorted(name for name in links if name.endswith("_URL")) == [
            "DATABASE_URL",
            "REDIS_URL",
            "SYNC_URL",
        ]
        assert len((await client.get(f"{api}/domains")).json()) == 1
        body = dict(REF)  # stored secrets are not needed again
        assert (await client.get(url, params=REF)).json()["secrets"] == []
    names = [item["application"]["name"] for item in (await client.get("/api/v1/deployments")).json()]
    assert len(names) == before + 4 and "manual" not in names

    fake.blueprint = "services: {db: redis}\napplications: {api: {port: 9000}}"
    response = await client.post(url, json=REF)
    assert response.status_code == 409 and "Use another name" in response.text


async def test_monitoring_in_blueprint(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    guide = (Path(__file__).parents[3] / "docs/autodeploy-yaml.md").read_text()
    example = next(
        text for text in re.findall(r"```yaml\n(.*?)```", guide, re.DOTALL) if "dashboards:" in text
    )
    fake.blueprint = example
    found = (await client.get("/api/v1/github/blueprint", params=REF)).json()
    assert (found["dashboards"], found["alerts"]) == (["Overview"], ["Orders fail"])

    async def own() -> dict[str, Any]:
        rows = (await client.get("/api/v1/dashboards")).json()
        return {row["name"]: row["id"] for row in rows if not row["built_in"]}

    async def rule() -> Any:
        rules = (await client.get("/api/v1/alerts/rules")).json()["rules"]
        return next(item for item in rules if item["name"] == "My Shop: Orders fail")

    created = await client.post("/api/v1/github/projects", json={**REF, "name": "My Shop"})
    assert created.status_code == 201, created.text
    before = await own()
    assert before.keys() == {"My Shop: Overview"}
    url = f"/api/v1/dashboards/{before['My Shop: Overview']}"
    content = (await client.get(url)).json()["content"]
    assert content["variables"][0]["selector"] == 'up{service="my-shop-api"}'
    assert 'service="my-shop-api", env=~"$env"' in content["panels"][0]["queries"][0]["expression"]
    assert content["panels"][1]["width"] == 12
    first = await rule()
    assert 'service="my-shop-api"' in first["content"]["expression"]
    assert (first["content"]["threshold"], first["content"]["severity"]) == (0.1, "critical")

    # Another project with the same file gets its own.
    other = await client.post("/api/v1/github/projects", json={**REF, "name": "other"})
    assert other.status_code == 201, other.text
    assert (await own()).keys() == {"My Shop: Overview", "other: Overview"}

    # Applied again: replaced, not doubled.
    project = (await client.get(f"/api/v1/projects/{created.json()['id']}")).json()
    apply = f"/api/v1/github/environments/{project['environments'][0]['id']}/blueprint"
    fake.blueprint = example.replace("threshold: 0.1", "threshold: 7\n    enabled: false")
    assert (await client.post(apply, json=REF)).status_code == 202
    second = await rule()
    assert (second["id"], second["content"]["threshold"], second["enabled"]) == (first["id"], 7, False)
    assert (await own())["My Shop: Overview"] == before["My Shop: Overview"]

    long = "x" * 60
    fake.blueprint = f"{WEB}\ndashboards: {{{long}: {{}}}}"
    refused = await client.post(apply, json=REF)
    assert refused.status_code == 409 and "shorter" in refused.text

    # Queries can read everything, so a member's request changes no dashboards or rules.
    member = {"email": "m@example.com", "password": ADMIN["password"]}
    user = (await client.post("/api/v1/users", json={**member, "role": "member"})).json()["id"]
    projects = (await client.get("/api/v1/projects")).json()
    owner = next(item["id"] for item in projects if item["environments"][0]["id"] in apply)
    await client.put(f"/api/v1/projects/{owner}/members/{user}", json={"level": "editor"})
    await client.post("/api/v1/auth/login", json=member)
    fake.blueprint = example
    assert (await client.post(apply, json=REF)).status_code == 202
    refused = await client.post("/api/v1/github/projects", json={**REF, "name": "third"})
    assert refused.status_code == 403
    await client.post("/api/v1/auth/login", json=ADMIN)
    assert (await rule())["content"]["threshold"] == 7
