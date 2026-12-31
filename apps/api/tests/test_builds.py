"""Builds from a local Git repository with the real BuildKit container."""

import asyncio
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from autodeploy.deployments.core.application.exceptions import BuildFailed
from autodeploy.deployments.core.application.handlers import run
from autodeploy.deployments.core.domain.entities import Commit
from autodeploy.deployments.infrastructure import builder
from autodeploy.deployments.infrastructure.builder import _inside
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.runtime.infrastructure.docker import DockerEngine
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.shared.infrastructure.jobs import Worker
from tests.helpers import deploy, drain, log_text, make_app
from tests.test_deployments import names

pytestmark = [pytest.mark.docker, pytest.mark.usefixtures("docker")]


class Repository:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self._git("init", "--quiet", "--initial-branch=main")

    def _git(self, *arguments: str) -> str:
        identity = ("-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false")
        result = subprocess.run(
            ["git", *identity, *arguments], cwd=self.path, check=True, capture_output=True, text=True
        )
        return result.stdout.strip()

    def commit(self, message: str, files: dict[str, str]) -> str:
        for name, content in files.items():
            (self.path / name).parent.mkdir(parents=True, exist_ok=True)
            (self.path / name).write_text(content)
        self._git("add", "--all")
        self._git("commit", "--quiet", "--message", message)
        return self._git("rev-parse", "HEAD")


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repository:
    repository = Repository(tmp_path / "remote")
    original = builder.clone

    async def clone(url: str, *rest: Any) -> Commit:
        return await original(f"file://{repository.path}", *rest)

    monkeypatch.setattr(builder, "GIT_PROTOCOLS", "file")
    monkeypatch.setattr(builder, "clone", clone)
    monkeypatch.setattr(run, "STABLE_SECONDS", 1)
    return repository


SOURCE = {"source": "git", "git_url": "https://git.test/x.git", "branch": "main", "image": None}


async def test_build_secrets_rollback_and_retention(
    client: httpx.AsyncClient,
    docker: DockerEngine,
    repository: Repository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(run, "KEEP_IMAGES", 2)
    # uuid4: a step cached by an earlier run prints nothing.
    dockerfile = f"""# syntax=docker/dockerfile:1
FROM alpine:3
ARG MODE
RUN --mount=type=secret,id=NPM_TOKEN : {uuid4()}; echo "mode=$MODE token=$(cat /run/secrets/NPM_TOKEN)"
COPY version /version
CMD ["sh", "-c", "trap 'exit 0' TERM; sleep 600 & wait"]
"""
    first = repository.commit("First\n\nbody", {"api/Dockerfile": dockerfile, "api/version": "1"})
    app = await make_app(client, **SOURCE, build_context="api", port=None)
    variables = [
        {"name": "NPM_TOKEN", "value": "npm-secret-token", "is_secret": True, "is_build": True},
        {"name": "MODE", "value": "fast", "is_secret": False, "is_build": True},
    ]
    await client.put(f"/api/v1/applications/{app['id']}/variables", json=variables)
    one = await deploy(client, app["id"])
    text = await log_text(client, one["id"])
    assert one["status"] == "active", text
    assert (one["commit_sha"], one["commit_message"]) == (first, "First\n\nbody")
    assert "mode=fast token=***" in text
    assert "npm-secret-token" not in text
    history = subprocess.run(
        ["docker", "history", "--no-trunc", one["image"]], capture_output=True, text=True, check=True
    )
    assert "npm-secret-token" not in history.stdout

    repository.commit("Second", {"api/version": "2"})
    two = await deploy(client, app["id"])
    assert two["commit_message"] == "Second"
    # An older commit by its id.
    body = {"ref": first}
    url = f"/api/v1/applications/{app['id']}/deployments"
    three = (await client.post(url, json=body)).json()
    await drain()
    assert (await client.get(f"/api/v1/deployments/{three['id']}")).json()["commit_sha"] == first

    # Two images are kept: the first deployment's is gone and can no longer be rolled back to.
    assert len(await docker.application_images(ApplicationID(UUID(app["id"])))) == 2
    assert (await client.post(f"/api/v1/deployments/{one['id']}/rollback")).status_code == 409
    assert (await client.post(f"/api/v1/deployments/{two['id']}/rollback")).status_code == 202
    await drain()
    newest = (await client.get("/api/v1/deployments", params={"application_id": app["id"]})).json()[0]
    assert (newest["status"], newest["image"], newest["commit_message"]) == ("active", two["image"], "Second")

    await client.delete(f"/api/v1/applications/{app['id']}")
    await drain()
    assert await docker.application_images(ApplicationID(UUID(app["id"]))) == []


async def test_static_site(client: httpx.AsyncClient, docker: DockerEngine, repository: Repository) -> None:
    repository.commit("Site", {"src/page.html": "<h1>hello</h1>"})
    command = "mkdir -p out && cp src/page.html out/index.html"
    app = await make_app(
        client,
        **SOURCE,
        build_strategy="static",
        build_command=command,
        static_output="out",
        port=None,  # set by the strategy, before anything depends on it
        health_path="/any/client/route",
        memory_mb=64,
    )
    assert app["port"] == 80
    result = await deploy(client, app["id"])
    assert result["status"] == "active", await log_text(client, result["id"])
    info = await docker.inspect((await names(docker, app["id"]))[0])
    assert info is not None
    (network,) = info["NetworkSettings"]["Networks"].values()
    async with httpx.AsyncClient() as http:
        assert (await http.get(f"http://{network['IPAddress']}/")).text == "<h1>hello</h1>"
        assert (await http.get(f"http://{network['IPAddress']}/.git/config")).text == "<h1>hello</h1>"


async def test_automatic_build(
    client: httpx.AsyncClient, docker: DockerEngine, repository: Repository
) -> None:
    server = (
        "const body = require('fs').readFileSync('built', 'utf8')\n"
        "require('http').createServer((_, answer) => answer.end(body)).listen(process.env.PORT)\n"
    )
    package = (
        '{"scripts": {"build": "echo mode=$MODE token=$TOKEN; echo $MODE > built", "start": "node index.js"}}'
    )
    repository.commit("Node", {"web/package.json": package, "web/index.js": server})
    app = await make_app(client, **SOURCE, build_strategy="auto", build_context="web", port=3000)
    for mode in ("fast", "slow"):  # a changed value alone builds again
        variables = [
            {"name": "TOKEN", "value": "automatic-secret", "is_secret": True, "is_build": True},
            {"name": "MODE", "value": mode, "is_secret": False, "is_build": True},
        ]
        await client.put(f"/api/v1/applications/{app['id']}/variables", json=variables)
        result = await deploy(client, app["id"])
        text = await log_text(client, result["id"])
        assert result["status"] == "active", text
        assert "automatic-secret" not in text
        info = await docker.inspect((await names(docker, app["id"]))[0])
        assert info is not None
        (network,) = info["NetworkSettings"]["Networks"].values()
        async with httpx.AsyncClient() as http:
            assert (await http.get(f"http://{network['IPAddress']}:3000/")).text.strip() == mode
    image = subprocess.run(["docker", "inspect", result["image"]], capture_output=True, text=True, check=True)
    assert "automatic-secret" not in image.stdout
    assert len(await docker.application_images(ApplicationID(UUID(app["id"])))) == 2
    await client.delete(f"/api/v1/applications/{app['id']}")
    await drain()
    assert await docker.application_images(ApplicationID(UUID(app["id"]))) == []


async def test_automatic_build_of_nothing(client: httpx.AsyncClient, repository: Repository) -> None:
    repository.commit("Nothing to run", {"notes.txt": "hello"})
    app = await make_app(client, **SOURCE, build_strategy="auto")
    assert "Could not work out how to build" in (await deploy(client, app["id"]))["error"]


async def test_failures_are_explained(client: httpx.AsyncClient, repository: Repository) -> None:
    repository.commit("Bad", {"Dockerfile": "FROM alpine:3\nRUN echo working; exit 7\n"})
    app = await make_app(client, **SOURCE)
    url = f"/api/v1/applications/{app['id']}"
    result = await deploy(client, app["id"])
    assert result["error"] == "The build failed, see the log"
    assert "exit code: 7" in await log_text(client, result["id"])

    await client.patch(url, json={"dockerfile_path": "Missing"})
    assert (await deploy(client, app["id"]))["error"] == "Missing does not exist in ."
    await client.patch(url, json={"branch": "nope"})
    assert "Could not fetch nope" in (await deploy(client, app["id"]))["error"]


async def test_build_can_be_cancelled_and_times_out(
    client: httpx.AsyncClient, repository: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository.commit("Slow", {"Dockerfile": "FROM alpine:3\nRUN echo started-$(date +%N); sleep 300\n"})
    app = await make_app(client, **SOURCE)
    deployment = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()
    worker = Worker()
    await worker.tick()
    async with asyncio.timeout(60):
        while (await client.get(f"/api/v1/deployments/{deployment['id']}")).json()["status"] != "building":
            await asyncio.sleep(0.1)
    await client.post(f"/api/v1/deployments/{deployment['id']}/cancel")
    await drain(worker)
    assert (await client.get(f"/api/v1/deployments/{deployment['id']}")).json()["status"] == "cancelled"

    monkeypatch.setattr(get_config(), "build_timeout_minutes", 0.05)
    assert "took longer" in (await deploy(client, app["id"]))["error"]


def test_symlinks_cannot_leave_the_repository(tmp_path: Path) -> None:
    root = tmp_path / "source"
    root.mkdir()
    (root / "etc").symlink_to("/etc")
    for path in ("etc", "etc/passwd", "../other", "a/../../x"):
        with pytest.raises(BuildFailed):
            _inside(root, path)
    assert _inside(root, "api/Dockerfile") == root / "api/Dockerfile"


async def test_deployments_leave_jobs_alone(
    client: httpx.AsyncClient, docker: DockerEngine, repository: Repository
) -> None:
    """The label of the application is also on its image, and a container gets those of its image."""
    repository.commit(
        "First", {"Dockerfile": 'FROM alpine:3\nCMD ["sh", "-c", "trap exit TERM; sleep 600 & wait"]\n'}
    )
    job = {"name": "slow", "command": "sleep 300"}
    app = await make_app(client, **SOURCE, port=None, jobs=[job])
    url = f"/api/v1/applications/{app['id']}"
    assert (await deploy(client, app["id"]))["status"] == "active"
    await client.post(f"{url}/jobs/slow/runs")
    worker = Worker()
    for _ in range(100):
        await worker.tick()
        (run,) = (await client.get(f"{url}/jobs/slow/runs")).json()
        if run["started_at"]:
            break
        await asyncio.sleep(0.1)
    (container,) = await docker.job_containers(ApplicationID(UUID(app["id"])))
    deployment = (await client.post(f"{url}/deployments", json={})).json()["id"]
    for _ in range(300):
        await worker.tick()
        state = (await client.get(f"/api/v1/deployments/{deployment}")).json()["status"]
        # Active comes first, then the old container goes.
        if state == "failed" or len(worker.running) == 1:
            break
        await asyncio.sleep(0.1)
    assert state == "active"
    health = await docker.health(container, "none")
    assert health and health.is_running
    assert len(await docker.application_containers(ApplicationID(UUID(app["id"])))) == 1
    await client.post(f"/api/v1/job-runs/{run['id']}/cancel")
    await drain(worker)
