"""Runs deployments. Worker only."""

import asyncio
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import structlog
from sqlalchemy import select

from autodeploy.core.crypto import decrypt_json
from autodeploy.core.db import session_scope, utcnow
from autodeploy.core.errors import AppError
from autodeploy.core.jobs import Job, JobContext, job
from autodeploy.deployments.logs import DeploymentLogger
from autodeploy.deployments.models import IN_PROGRESS, Deployment
from autodeploy.deployments.service import report
from autodeploy.infrastructure.containers import APP_LABEL, attach_platform, container_spec
from autodeploy.infrastructure.docker import DockerEngine, get_docker
from autodeploy.projects.schemas import AppConfig
from autodeploy.resources.service import linked_variables

log = structlog.get_logger("autodeploy.deployments")

MAX_ATTEMPTS = 3
STABLE_SECONDS = 10  # how long a container without a port must stay up to count as healthy


class DeploymentError(AppError):
    pass


@job("deployment.run")
async def run_deployment(ctx: JobContext) -> None:
    deployment_id = UUID(ctx.payload["deployment_id"])
    async with session_scope() as session:
        deployment = await session.get(Deployment, deployment_id)
        if deployment is None:
            return
        if deployment.status == "active":  # interrupted after going live: only the cleanup is left
            await remove_previous(get_docker(), deployment)
            return
        if deployment.status not in IN_PROGRESS:
            return
        if ctx.attempt > MAX_ATTEMPTS:
            deployment.error = "The worker stopped repeatedly during this deployment"
            deployment.move_to("failed")
            return
        if deployment.status != "queued":
            deployment.move_to("queued")
        deployment.started_at = utcnow()
        variables: dict[str, str] = decrypt_json(deployment.variables)

    async with DeploymentLogger(deployment_id, set(variables.values())) as output:
        run = DeploymentRun(deployment, variables, output, get_docker())
        try:
            async with session_scope() as session:
                run.use_resources(await linked_variables(session, deployment.application_id))
            await run.execute()
        except asyncio.CancelledError:
            async with session_scope() as session:
                cancelled = await session.scalar(select(Job.cancel_requested).where(Job.id == ctx.id))
            if (
                cancelled and not await run.is_live()
            ):  # otherwise the worker is shutting down and the next one starts over
                output.write("Cancelled")
                await run.undo()
                await run.finish("cancelled")
            raise
        except Exception as error:
            if await run.is_live():
                raise  # retried, which only repeats the cleanup
            if not isinstance(error, AppError):
                log.exception("deployment failed", deployment_id=str(deployment_id))
            message = str(error) or type(error).__name__
            output.write(f"Failed: {message}")
            await run.undo()
            await run.finish("failed", message)


class DeploymentRun:
    def __init__(
        self,
        deployment: Deployment,
        variables: dict[str, str],
        output: DeploymentLogger,
        docker: DockerEngine,
    ) -> None:
        self.deployment = deployment
        self.application = deployment.application
        self.config = AppConfig.model_validate(deployment.config)
        self.variables = variables
        self.output = output
        self.docker = docker
        self.stopped: list[str] = []  # previous containers to start again if this deployment fails

    def use_resources(self, provided: dict[str, str]) -> None:
        """Resolved now, not from the snapshot: credentials may have been rotated since."""
        for value in provided.values():
            self.output.hide(value)
            if password := urlsplit(value).password:
                self.output.hide(password)
        self.variables = {**provided, **self.variables}  # a variable the user set wins

    async def execute(self) -> None:
        image = await self._resolve_image()
        await self._enter("deploying")
        await self._start(image)
        await self._enter("health_check")
        await self._wait_until_healthy()
        await self._go_live()

    async def _enter(self, status: str) -> None:
        async with session_scope() as session:
            row = await session.get_one(Deployment, self.deployment.id)
            row.move_to(status)
            row.image = self.deployment.image
            if status == "deploying":
                await report(session, row)
        self.output.stage = status

    async def is_live(self) -> bool:
        """Once live, the new container must never be undone."""
        async with session_scope() as session:
            return (await session.get_one(Deployment, self.deployment.id)).status == "active"

    async def finish(self, status: str, error: str | None = None) -> None:
        await self.output.flush()  # viewers stop reading at the final status
        async with session_scope() as session:
            row = await session.get_one(Deployment, self.deployment.id)
            row.error = error
            row.move_to(status)
            await report(session, row)

    async def _resolve_image(self) -> str:
        if self.deployment.image:
            self.output.write(f"Using existing image {self.deployment.image}")
            return self.deployment.image
        if self.config.source != "image":
            raise DeploymentError("Building from source arrives with the build engine")
        assert self.config.image  # guaranteed by AppConfig
        self.output.write(f"Pulling {self.config.image}")
        await self.docker.pull(self.config.image, self.output.write)
        info = await self.docker.image(self.config.image)
        # Pin what the tag points to now, so a rollback gets this exact image.
        self.deployment.image = info["RepoDigests"][0] if info["RepoDigests"] else self.config.image
        return self.deployment.image

    async def _start(self, image: str) -> None:
        await self.docker.ensure_network(self.application.environment.network)
        await attach_platform(self.docker, self.application.environment.network)
        await self.docker.remove(self.deployment.container)  # left by an interrupted attempt
        if self.config.strategy == "recreate":
            for name in await previous_containers(self.docker, self.deployment):
                self.output.write(f"Stopping {name}")
                self.stopped.append(name)
                await self.docker.stop(name)
        self.output.write(f"Starting {self.deployment.container}")
        spec = container_spec(self.deployment, self.config, image, self.variables)
        await self.docker.create(self.deployment.container, spec)
        await self.docker.start(self.deployment.container)

    async def _wait_until_healthy(self) -> None:
        config = self.config
        started = time.monotonic()
        if not config.port:
            self.output.write(f"No port: the container has to stay up for {STABLE_SECONDS}s")
        else:
            self.output.write(
                f"Waiting up to {config.health_timeout}s for port {config.port}{config.health_path or ''}"
            )
        problem = "no answer"
        while True:
            info = await self.docker.inspect(self.deployment.container)
            if info is None:
                raise DeploymentError("The container disappeared")
            state = info["State"]
            if not state["Running"] or info["RestartCount"]:
                raise DeploymentError(f"The container exited with code {state['ExitCode']}")
            elapsed = time.monotonic() - started
            if not config.port:
                if elapsed >= STABLE_SECONDS:
                    return
            else:
                address = info["NetworkSettings"]["Networks"][self.application.environment.network][
                    "IPAddress"
                ]
                problem = await _probe(address, config.port, config.health_path)
                if not problem:
                    self.output.write(f"Healthy after {elapsed:.0f}s")
                    return
                if elapsed > config.health_timeout:
                    raise DeploymentError(f"Not healthy after {config.health_timeout}s: {problem}")
            await asyncio.sleep(1)

    async def _go_live(self) -> None:
        self.output.write("Live")
        await self.output.flush()
        async with session_scope() as session:
            previous = await session.scalar(
                select(Deployment).where(
                    Deployment.application_id == self.application.id, Deployment.status == "active"
                )
            )
            if previous:
                previous.move_to("rolled_back" if self.deployment.trigger == "rollback" else "superseded")
                await session.flush()
            row = await session.get_one(Deployment, self.deployment.id)
            row.move_to("active")
            row.application.runtime_status = "running"
            await report(session, row)
        await remove_previous(self.docker, self.deployment)

    async def undo(self) -> None:
        """Remove the new container and bring the previous one back. Never raises: it runs while failing."""
        try:
            if await self.docker.inspect(self.deployment.container):
                for line in await self.docker.logs(self.deployment.container, 100):
                    self.output.write(f"[container] {line}")
                await self.docker.remove(self.deployment.container)
            for name in self.stopped:
                self.output.write(f"Starting {name} again")
                await self.docker.start(name)
        except Exception as error:
            log.exception("undo failed", deployment_id=str(self.deployment.id))
            self.output.write(f"Cleanup failed: {error}")


async def previous_containers(docker: DockerEngine, deployment: Deployment) -> list[str]:
    found = await docker.containers(f"{APP_LABEL}={deployment.application_id}")
    names = [container["Names"][0].lstrip("/") for container in found]
    return [name for name in names if name != deployment.container]


async def remove_previous(docker: DockerEngine, deployment: Deployment) -> None:
    for name in await previous_containers(docker, deployment):
        await docker.stop(name)
        await docker.remove(name)


async def _probe(address: str, port: int, path: str | None) -> str:
    """Empty when healthy, otherwise the reason."""
    try:
        if path is None:
            _, writer = await asyncio.wait_for(asyncio.open_connection(address, port), 3)
            writer.close()
            return ""
        async with httpx.AsyncClient(timeout=5) as http:
            response = await http.get(f"http://{address}:{port}{path}")
        return "" if response.status_code < 400 else f"{path} answered {response.status_code}"
    except (OSError, TimeoutError, httpx.HTTPError) as error:
        return str(error) or type(error).__name__
