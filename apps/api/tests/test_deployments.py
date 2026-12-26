"""Deployments against the local Docker engine."""

import asyncio
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest

from autodeploy.deployments.core.application.handlers import run
from autodeploy.deployments.infrastructure.orm import DeploymentORM
from autodeploy.runtime.core.domain.labels import APP_LABEL
from autodeploy.runtime.infrastructure.docker import DockerEngine, get_docker
from autodeploy.runtime.presentation.jobs import report_runtime
from autodeploy.shared.infrastructure.db.session import session_scope
from autodeploy.shared.infrastructure.jobs import Worker
from autodeploy.unit_of_work import SAUnitOfWork
from tests.helpers import deploy, drain, log_text, make_app

pytestmark = pytest.mark.docker


@pytest.fixture(autouse=True)
async def docker() -> AsyncIterator[DockerEngine]:
    """Remove only what this test created."""
    engine = get_docker()
    before = {c["Id"] for c in await engine.containers(APP_LABEL)}, await engine.networks()
    yield engine
    async with SAUnitOfWork() as uow:
        apps = [str(application.id) for application in await uow.applications.list_all()]
        networks = {environment.network for environment in await uow.environments.list_all()}
    for app in apps:
        for container in await engine.containers(f"{APP_LABEL}={app}"):
            if container["Id"] not in before[0]:
                await engine.remove(container["Id"])
        for tag in await engine.image_tags(f"{APP_LABEL}={app}"):
            await engine.remove_image(tag)
    for network in networks - before[1]:
        await engine.remove_network(network)


async def names(engine: DockerEngine, app_id: str) -> list[str]:
    return [c["Names"][0].lstrip("/") for c in await engine.containers(f"{APP_LABEL}={app_id}")]


async def test_deploy_replace_rollback_delete(client: httpx.AsyncClient, docker: DockerEngine) -> None:
    app = await make_app(client, health_path="/", memory_mb=64)
    secret = [{"name": "API_TOKEN", "value": "super-secret-value"}]
    await client.put(f"/api/v1/applications/{app['id']}/variables", json=secret)

    first = await deploy(client, app["id"])
    assert first["status"] == "active", first
    assert "@sha256:" in first["image"]
    info = await docker.inspect((await names(docker, app["id"]))[0])
    assert info is not None
    environment = dict(item.split("=", 1) for item in info["Config"]["Env"])
    assert (environment["PORT"], environment["API_TOKEN"]) == ("80", "super-secret-value")
    setup = (await client.get(f"/api/v1/applications/{app['id']}/errors/setup")).json()
    assert (environment["SENTRY_DSN"], environment["SENTRY_ENVIRONMENT"]) == (setup["dsn"], "production")
    assert info["HostConfig"]["Memory"] == 64 * 1024**2
    assert info["HostConfig"]["Privileged"] is False

    own = [*secret, {"name": "SENTRY_DSN", "value": "https://key@errors.example.com/1"}]
    await client.put(f"/api/v1/applications/{app['id']}/variables", json=own)
    second = await deploy(client, app["id"])
    info = await docker.inspect((await names(docker, app["id"]))[0])
    assert info is not None
    assert "SENTRY_DSN=https://key@errors.example.com/1" in info["Config"]["Env"]
    assert not any(item.startswith("SENTRY_ENVIRONMENT=") for item in info["Config"]["Env"])
    assert second["status"] == "active"
    assert len(await names(docker, app["id"])) == 1
    assert (await client.get(f"/api/v1/deployments/{first['id']}")).json()["status"] == "superseded"

    await client.put(f"/api/v1/applications/{app['id']}/variables", json=[])
    response = await client.post(f"/api/v1/deployments/{first['id']}/rollback")
    assert response.status_code == 202
    await drain()
    assert (await client.get(f"/api/v1/deployments/{second['id']}")).json()["status"] == "rolled_back"
    info = await docker.inspect((await names(docker, app["id"]))[0])
    assert info is not None
    assert "API_TOKEN=super-secret-value" in info["Config"]["Env"]  # from the snapshot

    await client.post(f"/api/v1/applications/{app['id']}/actions/stop")
    await drain()
    assert (await client.get(f"/api/v1/applications/{app['id']}")).json()["runtime_status"] == "stopped"

    await client.delete(f"/api/v1/applications/{app['id']}")
    await drain()
    assert await names(docker, app["id"]) == []
    assert (await client.delete(f"/api/v1/environments/{app['environment']['id']}")).status_code == 204
    network = "ad-env-" + app["environment"]["id"].replace("-", "")[-12:]
    assert network in await docker.networks()
    await drain()
    assert network not in await docker.networks()


async def test_failed_rolling_deploy_keeps_the_old_container(
    client: httpx.AsyncClient, docker: DockerEngine
) -> None:
    app = await make_app(client)
    good = await deploy(client, app["id"])
    before = await names(docker, app["id"])
    await client.put(
        f"/api/v1/applications/{app['id']}/variables", json=[{"name": "PASSWORD", "value": "hunter2hunter2"}]
    )
    await client.patch(
        f"/api/v1/applications/{app['id']}", json={"start_command": "echo pw=$PASSWORD && exit 3"}
    )
    bad = await deploy(client, app["id"])
    assert (bad["status"], bad["error"]) == ("failed", "The container exited with code 3")
    assert await names(docker, app["id"]) == before
    assert (await client.get(f"/api/v1/deployments/{good['id']}")).json()["status"] == "active"
    text = await log_text(client, bad["id"])
    assert "pw=***" in text
    assert "hunter2" not in text


async def test_failed_recreate_starts_the_old_container_again(
    client: httpx.AsyncClient, docker: DockerEngine
) -> None:
    app = await make_app(client, strategy="recreate")
    await deploy(client, app["id"])
    before = await names(docker, app["id"])
    await client.patch(
        f"/api/v1/applications/{app['id']}", json={"health_path": "/nope", "health_timeout": 5}
    )
    bad = await deploy(client, app["id"])
    assert "/nope answered 404" in bad["error"]
    assert await names(docker, app["id"]) == before
    info = await docker.inspect(before[0])
    assert info is not None and info["State"]["Running"]


async def test_cancel_removes_the_new_container(client: httpx.AsyncClient, docker: DockerEngine) -> None:
    app = await make_app(client, health_path="/never", health_timeout=600)
    deployment = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()
    worker = Worker()
    await worker.tick()
    async with asyncio.timeout(30):
        while (await client.get(f"/api/v1/deployments/{deployment['id']}")).json()[
            "status"
        ] != "health_check":
            await asyncio.sleep(0.1)
    assert (await client.post(f"/api/v1/deployments/{deployment['id']}/cancel")).status_code == 202
    await drain(worker)
    assert (await client.get(f"/api/v1/deployments/{deployment['id']}")).json()["status"] == "cancelled"
    assert await names(docker, app["id"]) == []


async def test_newer_deployment_cancels_waiting_ones(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    url = f"/api/v1/applications/{app['id']}/deployments"
    first = (await client.post(url)).json()
    await client.post(url)
    assert (await client.get(f"/api/v1/deployments/{first['id']}")).json()["status"] == "cancelled"
    await drain()
    listed = (await client.get("/api/v1/deployments", params={"application_id": app["id"]})).json()
    assert [d["status"] for d in listed] == ["active", "cancelled"]


async def test_interrupted_deployment_starts_over(client: httpx.AsyncClient, docker: DockerEngine) -> None:
    app = await make_app(client)
    deployment = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()
    async with session_scope() as session:  # as if the worker died while deploying
        row = await session.get_one(DeploymentORM, UUID(deployment["id"]))
        row.status = "deploying"
    await drain()
    assert (await client.get(f"/api/v1/deployments/{deployment['id']}")).json()["status"] == "active"
    await report_runtime()
    assert (await client.get(f"/api/v1/applications/{app['id']}")).json()["runtime_status"] == "running"


async def test_worker_app_without_port(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "STABLE_SECONDS", 2)
    app = await make_app(
        client, name="worker", port=None, start_command="echo ready; trap 'exit 0' TERM; sleep 600 & wait"
    )
    assert (await deploy(client, app["id"]))["status"] == "active"


async def test_concurrent_network_attachment(docker: DockerEngine) -> None:
    """Two applications deployed at once into a new environment."""
    network, name = f"ad-env-{uuid4().hex[-12:]}", f"ad-test-{uuid4().hex[-12:]}"
    await docker.pull("nginx:alpine", lambda _: None)  # creating a container does not pull its image
    await docker.ensure_network(network)
    try:
        await docker.create(name, {"Image": "nginx:alpine"})
        assert all(await asyncio.gather(*(docker.connect(network, name) for _ in range(8))))
    finally:
        await docker.remove(name)
        await docker.remove_network(network)


async def test_snapshot_from_an_older_version(client: httpx.AsyncClient) -> None:
    """Settings added by an upgrade are missing in deployments made before it."""
    app = await make_app(client)
    old = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()
    async with session_scope() as session:
        row = await session.get_one(DeploymentORM, UUID(old["id"]))
        row.config = {"image": "nginx:alpine", "port": 80}
        row.status, row.image = "superseded", "nginx:alpine"
    assert (await client.post(f"/api/v1/deployments/{old['id']}/rollback")).status_code == 202
