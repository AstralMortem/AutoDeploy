"""Docker Engine API over its Unix socket. Only the worker may import this (docs/adr.md, decision 4)."""

import json
from collections.abc import Callable
from functools import lru_cache
from typing import Any
from uuid import UUID

import httpx

from autodeploy.deployments.core.domain.entities import Deployment
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.runtime.core.application.exceptions import ContainerEngineFailed
from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.runtime.core.domain.labels import APP_LABEL, JOB_LABEL, MANAGED
from autodeploy.runtime.core.domain.value_objects import AppContainer, ContainerHealth
from autodeploy.runtime.infrastructure.containers import container_spec, job_spec
from autodeploy.shared.infrastructure.config import get_config


class DockerEngine(IContainerEngine):
    def __init__(self, socket: str, *, observability: bool = False) -> None:
        self._observability = observability
        self._http = httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(uds=socket),
            base_url="http://docker/v1.44",
            timeout=httpx.Timeout(60, connect=5),
        )

    async def _call(self, method: str, path: str, **options: Any) -> httpx.Response:
        response = await self._http.request(method, path, **options)
        if response.is_error:
            raise ContainerEngineFailed(_message(response), response.status_code)
        return response

    async def _call_unless(self, code: int, method: str, path: str, **options: Any) -> bool:
        """False when the engine answers `code`, for example 404 on deleting something already gone."""
        try:
            await self._call(method, path, **options)
        except ContainerEngineFailed as error:
            if error.status != code:
                raise
            return False
        return True

    # --- images

    async def pull(self, image: str, on_line: Callable[[str], None]) -> None:
        name, _, tag = image.rpartition(":")
        # "host:5000/app" has a colon but no tag; "app@sha256:..." must be passed whole.
        params = {"fromImage": image} if "@" in image else {"fromImage": name, "tag": tag}
        if "@" not in image and (not name or "/" in tag):
            params = {"fromImage": image, "tag": "latest"}
        async with self._http.stream("POST", "/images/create", params=params, timeout=600) as response:
            if response.is_error:
                await response.aread()
                raise ContainerEngineFailed(_message(response), response.status_code)
            async for line in response.aiter_lines():
                event = json.loads(line)
                if "error" in event:
                    raise ContainerEngineFailed(event["error"], 500)
                if event.get("status") and not event.get("progress"):
                    on_line(f"{event['id']}: {event['status']}" if event.get("id") else event["status"])

    async def image(self, name: str) -> dict[str, Any]:
        result: dict[str, Any] = (await self._call("GET", f"/images/{name}/json")).json()
        return result

    async def pin(self, image: str) -> str:
        digests = (await self.image(image))["RepoDigests"]
        return str(digests[0]) if digests else image

    async def has_image(self, name: str) -> bool:
        return await self._call_unless(404, "GET", f"/images/{name}/json")

    async def image_tags(self, label: str) -> list[str]:
        params = {"filters": json.dumps({"label": [label]})}
        images = (await self._call("GET", "/images/json", params=params)).json()
        return [tag for image in images for tag in image["RepoTags"] or []]

    async def application_images(self, application_id: ApplicationID) -> list[str]:
        return await self.image_tags(f"{APP_LABEL}={application_id}")

    async def remove_image(self, name: str) -> None:
        """Remove a tag; its layers go with the last one. Images in use stay."""
        try:
            await self._call("DELETE", f"/images/{name}")
        except ContainerEngineFailed as error:
            if error.status not in (404, 409):
                raise

    # --- networks

    async def ensure_network(self, name: str) -> None:
        body = {"Name": name, "Driver": "bridge", "Labels": {MANAGED: "true"}}
        if await self._call_unless(404, "GET", f"/networks/{name}"):
            return
        await self._call_unless(409, "POST", "/networks/create", json=body)

    async def remove_network(self, name: str) -> None:
        """Detach what the platform attached, then remove. Fails if application containers are still there."""
        try:
            network = (await self._call("GET", f"/networks/{name}")).json()
        except ContainerEngineFailed as error:
            if error.status == 404:
                return
            raise
        for container in network.get("Containers", {}):
            await self._call(
                "POST", f"/networks/{name}/disconnect", json={"Container": container, "Force": True}
            )
        await self._call_unless(404, "DELETE", f"/networks/{name}")

    async def networks(self) -> set[str]:
        filters = json.dumps({"label": [f"{MANAGED}=true"]})
        found = (await self._call("GET", "/networks", params={"filters": filters})).json()
        return {network["Name"] for network in found}

    async def connect(self, network: str, container: str, aliases: list[str] | None = None) -> bool:
        """Attach a platform container to a network. False when that container does not exist."""
        info = await self.inspect(container)
        if info is None:
            return False
        if network not in info["NetworkSettings"]["Networks"]:
            body = {"Container": container, "EndpointConfig": {"Aliases": aliases or []}}
            try:
                await self._call("POST", f"/networks/{network}/connect", json=body)
            except ContainerEngineFailed:
                # Two deployments may attach it at the same time.
                info = await self.inspect(container)
                if info is None or network not in info["NetworkSettings"]["Networks"]:
                    raise
        return True

    async def volumes(self) -> set[str]:
        return {item["Name"] for item in (await self._call("GET", "/volumes")).json()["Volumes"] or []}

    # --- containers

    async def containers(self, label: str) -> list[dict[str, Any]]:
        params = {"all": "true", "filters": json.dumps({"label": [label]})}
        result: list[dict[str, Any]] = (await self._call("GET", "/containers/json", params=params)).json()
        return result

    async def inspect(self, container: str) -> dict[str, Any] | None:
        try:
            result: dict[str, Any] = (await self._call("GET", f"/containers/{container}/json")).json()
        except ContainerEngineFailed as error:
            if error.status == 404:
                return None
            raise
        return result

    async def application_containers(self, application_id: ApplicationID | None = None) -> list[AppContainer]:
        label = f"{APP_LABEL}={application_id}" if application_id else APP_LABEL
        return [
            AppContainer(
                id=item["Id"],
                name=item["Names"][0].lstrip("/"),
                application_id=ApplicationID(UUID(item["Labels"][APP_LABEL])),
                state=item["State"],
            )
            for item in await self.containers(label)
            if JOB_LABEL not in item["Labels"]
        ]

    async def exists(self, container: str) -> bool:
        return await self.inspect(container) is not None

    async def health(self, container: str, network: str) -> ContainerHealth | None:
        info = await self.inspect(container)
        if info is None:
            return None
        attached = info["NetworkSettings"]["Networks"].get(network) or {}
        return ContainerHealth(
            is_running=info["State"]["Running"],
            restarts=info["RestartCount"],
            exit_code=info["State"]["ExitCode"],
            address=attached.get("IPAddress", ""),
        )

    async def create_application(self, deployment: Deployment, image: str, variables: dict[str, str]) -> None:
        spec = container_spec(deployment, image, variables, observability=self._observability)
        await self.create(deployment.container, spec)

    async def create_job(
        self, name: str, deployment: Deployment, image: str, variables: dict[str, str], command: str
    ) -> None:
        await self.create(
            name, job_spec(deployment, image, variables, command, observability=self._observability)
        )

    async def job_containers(self, application_id: ApplicationID) -> list[str]:
        return [item["Id"] for item in await self.containers(f"{JOB_LABEL}={application_id}")]

    async def create(self, name: str, spec: dict[str, Any]) -> None:
        await self._call("POST", "/containers/create", params={"name": name}, json=spec)

    async def start(self, container: str) -> None:
        await self._call("POST", f"/containers/{container}/start")

    async def stop(self, container: str, seconds: int = 15) -> None:
        await self._call_unless(
            404, "POST", f"/containers/{container}/stop", params={"t": seconds}, timeout=seconds + 30
        )

    async def restart(self, container: str) -> None:
        await self._call("POST", f"/containers/{container}/restart", params={"t": 15}, timeout=60)

    async def remove(self, container: str) -> None:
        await self._call_unless(404, "DELETE", f"/containers/{container}", params={"force": "true"})

    async def remove_volume(self, name: str) -> None:
        await self._call_unless(404, "DELETE", f"/volumes/{name}")

    async def logs(self, container: str, tail: int = 200) -> list[str]:
        params = {"stdout": "true", "stderr": "true", "timestamps": "true", "tail": str(tail)}
        response = await self._call("GET", f"/containers/{container}/logs", params=params)
        return _demultiplex(response.content)


def _demultiplex(data: bytes) -> list[str]:
    """Without a TTY the engine frames output: 1 byte stream, 3 zero, 4 length, then that many bytes."""
    offset, text = 0, bytearray()
    while offset + 8 <= len(data):
        size = int.from_bytes(data[offset + 4 : offset + 8])
        text += data[offset + 8 : offset + 8 + size]
        offset += 8 + size
    return text.decode(errors="replace").splitlines()


def _message(response: httpx.Response) -> str:
    try:
        return str(response.json()["message"])
    except ValueError, KeyError:
        return f"Docker answered {response.status_code}"


@lru_cache
def get_docker() -> DockerEngine:
    config = get_config()
    return DockerEngine(config.docker_socket, observability=config.observability)
