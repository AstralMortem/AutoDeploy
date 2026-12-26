import json
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest

from autodeploy.deployments.core.domain.enums import DeploymentStatus
from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.networking.infrastructure.cloudflare import CloudflareDns
from autodeploy.networking.infrastructure.verifier import PATH, HttpDomainVerifier
from autodeploy.networking.presentation.jobs import reconcile_routes, sync_platform_routes, verify_pending
from autodeploy.networking.presentation.providers import get_verifier
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.unit_of_work import SAUnitOfWork
from tests.helpers import drain, make_app


@pytest.fixture
def reachable(monkeypatch: pytest.MonkeyPatch) -> set[str]:
    """Hostnames that lead to this server."""
    hosts: set[str] = set()

    async def check(self: HttpDomainVerifier, hostname: str, server_ip: str | None) -> str:
        return "" if hostname in hosts else "No DNS record yet"

    monkeypatch.setattr(HttpDomainVerifier, "check", check)
    return hosts


def routes(name: str) -> dict[str, Any] | None:
    path: Path = get_config().traefik_dir / f"{name}.yml"
    return json.loads(path.read_text())["http"] if path.exists() else None


async def live_app(client: httpx.AsyncClient, **config: Any) -> tuple[dict[str, Any], str]:
    """An application with a live deployment, without starting a container."""
    app = await make_app(client, **config)
    created = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()
    async with SAUnitOfWork() as uow:
        deployment = await uow.deployments.get(DeploymentID(UUID(created["id"])))
        assert deployment
        deployment.status = DeploymentStatus.ACTIVE
        await uow.deployments.update(deployment)
        await uow.commit()
        return app, deployment.container


async def add(client: httpx.AsyncClient, app: dict[str, Any], **body: Any) -> httpx.Response:
    return await client.post(f"/api/v1/applications/{app['id']}/domains", json=body)


async def test_certificate_only_after_verification(client: httpx.AsyncClient, reachable: set[str]) -> None:
    app, container = await live_app(client)
    name = "app-" + app["id"].replace("-", "")
    domain = (await add(client, app, hostname="Shop.Example.com.")).json()
    assert domain["hostname"] == "shop.example.com"
    await drain()

    config = routes(name)
    assert config
    assert config["services"][name]["loadBalancer"]["servers"] == [{"url": f"http://{container}:80"}]
    assert [r["entryPoints"] for r in config["routers"].values()] == [["web"]]
    listed = (await client.get(f"/api/v1/applications/{app['id']}/domains")).json()
    assert (listed[0]["verified"], listed[0]["message"]) == (False, "No DNS record yet")

    reachable.add("shop.example.com")
    await verify_pending()
    config = routes(name)
    assert config
    assert config["routers"][f"{name}-0-tls"]["tls"] == {"certResolver": "letsencrypt"}
    assert config["routers"][f"{name}-0"]["middlewares"] == ["https-redirect@file"]

    await client.delete(f"/api/v1/domains/{domain['id']}")
    await drain()
    assert routes(name) is None


async def test_conflicts(client: httpx.AsyncClient, reachable: set[str]) -> None:
    await client.put("/api/v1/settings", json={"platform_domain": "panel.example.com"})
    app, _ = await live_app(client)
    assert (await add(client, app, hostname="panel.example.com")).status_code == 409
    assert (await add(client, app, hostname="a.example.com")).status_code == 201
    assert (await add(client, app, hostname="a.example.com")).status_code == 409
    assert (await add(client, app)).status_code == 409  # no applications domain
    for bad in ("localhost", "a b.com", "x.com`) || Host(`y.com", "https://x.com", "-a.com"):
        assert (await add(client, app, hostname=bad)).status_code == 422, bad
    worker, _ = await live_app(client, port=None)
    assert (await add(client, worker, hostname="b.example.com")).status_code == 400


async def test_generated_domains(client: httpx.AsyncClient, reachable: set[str]) -> None:
    await client.put("/api/v1/settings", json={"apps_domain": "apps.example.com"})
    hostnames = []
    for name in ("web", "web", "a" * 40):
        app = await make_app(client, name=name)
        (domain,) = (await client.get(f"/api/v1/applications/{app['id']}/domains")).json()
        hostnames.append(domain["hostname"])
    assert hostnames[0] == "web-production.apps.example.com"
    assert hostnames[1].startswith("web-production-")
    assert all(len(hostname.split(".")[0]) <= 63 for hostname in hostnames)


async def test_panel_stays_on_ip_until_domain_works(client: httpx.AsyncClient, reachable: set[str]) -> None:
    await client.put("/api/v1/settings", json={"platform_domain": "panel.example.com"})
    await sync_platform_routes()
    config = routes("platform")
    assert config and config["routers"]["platform"]["rule"] == "PathPrefix(`/`)"

    reachable.add("panel.example.com")
    await sync_platform_routes()
    config = routes("platform")
    assert config and "platform" not in config["routers"]
    # Applications reach the receiver of errors through Traefik, and nothing else of the panel.
    assert (
        config["routers"]["errors"]["rule"] == "Host(`ad-traefik`) && PathRegexp(`^/api/[0-9]+/envelope/$`)"
    )
    assert config["routers"]["platform-0-tls"]["rule"] == "Host(`panel.example.com`)"
    # The well-known path that verification depends on.
    assert (await client.get(PATH)).text == get_verifier().fingerprint()


@pytest.mark.parametrize(
    ("setting", "owner"), [("grafana_domain", "grafana"), ("glitchtip_host", "glitchtip")]
)
async def test_observability_routes(
    client: httpx.AsyncClient,
    reachable: set[str],
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
    owner: str,
) -> None:
    monkeypatch.setattr(get_config(), setting, "site.example.com")
    await sync_platform_routes()
    assert routes(owner) is None  # never over plain HTTP: it has a login form
    reachable.add("site.example.com")
    await sync_platform_routes()
    await reconcile_routes()  # keeps it, although no application owns it
    config = routes(owner)
    assert config and config["routers"][f"{owner}-0"]["middlewares"] == ["https-redirect@file"]


async def test_orphaned_routes_are_removed(client: httpx.AsyncClient) -> None:
    orphan = get_config().traefik_dir / "app-gone.yml"
    orphan.write_text("{}")
    await reconcile_routes()
    assert not orphan.exists()


async def test_cloudflare_records(
    client: httpx.AsyncClient, reachable: set[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    records: list[dict[str, str]] = []

    async def call(self: CloudflareDns, token: str, method: str, path: str, **options: Any) -> Any:
        assert token == "cf-token-value"
        calls.append((method, path))
        if path == "/zones":
            name = options["params"].get("name")
            return [{"id": "z1"}] if name in (None, "example.com") else []
        if method == "GET":
            return records
        return {"id": "r1"}

    monkeypatch.setattr(CloudflareDns, "call", call)
    settings = {"server_ip": "203.0.113.7"}
    await client.put("/api/v1/settings", json=settings)
    assert (
        await client.put("/api/v1/settings/cloudflare", json={"token": "cf-token-value"})
    ).status_code == 204
    assert "cf-token" not in (await client.get("/api/v1/settings/cloudflare")).text

    app, _ = await live_app(client)
    domain = (await add(client, app, hostname="shop.example.com")).json()
    await drain()
    assert ("POST", "/zones/z1/dns_records") in calls
    await client.delete(f"/api/v1/domains/{domain['id']}")
    await drain()
    assert calls[-1] == ("DELETE", "/zones/z1/dns_records/r1")

    # Somebody else's record is neither changed nor, later, deleted.
    calls.clear()
    records.append({"type": "A", "content": "198.51.100.1", "id": "theirs"})
    domain = (await add(client, app, hostname="old.example.com")).json()
    await drain()
    listed = (await client.get(f"/api/v1/applications/{app['id']}/domains")).json()
    assert "already has another record: A 198.51.100.1" in listed[0]["message"]
    await client.delete(f"/api/v1/domains/{domain['id']}")
    await drain()
    assert {method for method, _ in calls} == {"GET"}
