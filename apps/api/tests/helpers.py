import asyncio
from typing import Any
from uuid import uuid4

import httpx

import autodeploy.worker  # noqa: F401  # registers the jobs
from autodeploy.shared.infrastructure.jobs import Worker


async def drain(worker: Worker | None = None) -> None:
    """Run queued jobs until none is left."""
    worker = worker or Worker()
    while True:
        await worker.tick()
        if not worker.running:
            return
        await asyncio.gather(*(task for _, task in worker.running.values()), return_exceptions=True)


async def make_app(client: httpx.AsyncClient, **config: Any) -> dict[str, Any]:
    """An application in the production environment of a new project."""
    project = await client.post("/api/v1/projects", json={"name": f"project {uuid4()}"})
    assert project.status_code == 201, project.text
    environment = project.json()["environments"][0]["id"]
    body = {"name": "web", "image": "nginx:alpine", "port": 80, **config}
    response = await client.post(f"/api/v1/environments/{environment}/applications", json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


async def deploy(client: httpx.AsyncClient, app_id: str) -> dict[str, Any]:
    """Deploy and return the finished deployment."""
    response = await client.post(f"/api/v1/applications/{app_id}/deployments")
    assert response.status_code == 202, response.text
    await drain()
    result: dict[str, Any] = (await client.get(f"/api/v1/deployments/{response.json()['id']}")).json()
    return result


async def log_text(client: httpx.AsyncClient, deployment_id: str) -> str:
    return (await client.get(f"/api/v1/deployments/{deployment_id}/stream")).text
