"""Runs deployments. Worker only.

A run takes minutes, so it is not one transaction: every step is stored in one of its own.
"""

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import structlog

from autodeploy.deployments.core.application.commands import RunDeploymentCommand
from autodeploy.deployments.core.application.exceptions import DeploymentFailed
from autodeploy.deployments.core.application.log import DeploymentLogger
from autodeploy.deployments.core.application.ports import (
    IBuilder,
    IDeploymentsUnitOfWork,
    IHealthProbe,
    IInstallationTokens,
)
from autodeploy.deployments.core.application.services import report
from autodeploy.deployments.core.domain.entities import Deployment
from autodeploy.deployments.core.domain.enums import DeploymentStatus
from autodeploy.networking.core.application.services import RouteSync
from autodeploy.observability.core.application.services import error_dsn
from autodeploy.operations.core.application.services import emit
from autodeploy.operations.core.domain.enums import EventLevel
from autodeploy.projects.core.domain.enums import DeployStrategy, RuntimeStatus, Source
from autodeploy.projects.core.domain.ids import ApplicationID
from autodeploy.resources.core.application.ports import Providers
from autodeploy.resources.core.application.services import linked_variables
from autodeploy.resources.core.domain.enums import ResourceStatus
from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.runtime.core.application.services import attach_platform
from autodeploy.runtime.core.domain.labels import APP_LABEL, image_repository
from autodeploy.runtime.core.domain.value_objects import PlatformContainer
from autodeploy.shared.core.application.exceptions import ApplicationError
from autodeploy.shared.core.application.handlers import CommandHandler
from autodeploy.shared.core.application.ports.cipher import ICipher
from autodeploy.shared.core.domain.exceptions import DomainError

log = structlog.get_logger("autodeploy.deployments")

MAX_ATTEMPTS = 3
DRAIN_SECONDS = 3  # Traefik reloads and open requests finish before the old container stops
KEEP_IMAGES = 5
STABLE_SECONDS = 10  # how long a container without a port must stay up to count as healthy
RESOURCE_SECONDS = 60  # resources created together with the application may need a moment


@dataclass(slots=True, frozen=True)
class RunTools:
    """What a run works with, besides the database."""

    engine: IContainerEngine
    platform: Sequence[PlatformContainer]
    builder: IBuilder
    tokens: IInstallationTokens
    probe: IHealthProbe
    routes: RouteSync
    providers: Providers
    cipher: ICipher


class RunDeploymentCommandHandler(CommandHandler[RunDeploymentCommand, None]):
    def __init__(self, new_uow: Callable[[], IDeploymentsUnitOfWork], tools: RunTools) -> None:
        self._new_uow = new_uow
        self._uow = new_uow()
        self._tools = tools

    async def handle(self, cmd: RunDeploymentCommand) -> None:
        deployment = await self._begin(cmd)
        if deployment is None:
            return
        if deployment.is_active:  # interrupted after going live: only the cleanup is left
            await self._tools.routes.sync(deployment.application.id)
            await _clean_up(self._uow, self._tools.engine, deployment)
            return
        snapshot: dict[str, dict[str, Any]] = self._tools.cipher.decrypt_json(deployment.variables)
        secrets = {item["value"] for item in snapshot.values() if item["secret"]}
        async with DeploymentLogger(self._new_uow(), deployment.id, secrets) as output:
            await self._run(cmd, DeploymentRun(self._uow, self._tools, deployment, snapshot, output))

    async def _begin(self, cmd: RunDeploymentCommand) -> Deployment | None:
        """The deployment, or None when there is nothing to do."""
        async with self._uow:
            deployment = await self._uow.deployments.get(cmd.deployment_id)
            if deployment is None or deployment.is_active:
                return deployment
            if not deployment.status.in_progress:
                return None
            exhausted = cmd.attempt > MAX_ATTEMPTS
            if exhausted:
                deployment.finish(
                    DeploymentStatus.FAILED, "The worker stopped repeatedly during this deployment"
                )
            else:
                deployment.begin()
            await self._uow.deployments.update(deployment)
            await self._uow.commit()
        return None if exhausted else deployment

    async def _run(self, cmd: RunDeploymentCommand, run: DeploymentRun) -> None:
        try:
            await run.use_resources()
            await run.execute()
        except asyncio.CancelledError:
            async with self._uow:
                cancelled = await self._uow.jobs.is_cancel_requested(cmd.job_id)
            # Otherwise the worker is shutting down and the next one starts over.
            if cancelled and not await run.is_live():
                run.output.write("Cancelled")
                await run.undo()
                await run.finish(DeploymentStatus.CANCELLED)
            raise
        except Exception as error:
            if await run.is_live():
                raise  # retried, which only repeats the cleanup
            if not isinstance(error, ApplicationError | DomainError):
                log.exception("deployment failed", deployment_id=str(cmd.deployment_id))
            message = str(error) or type(error).__name__
            run.output.write(f"Failed: {message}")
            await run.undo()
            await run.finish(DeploymentStatus.FAILED, message)


def error_reporting(cipher: ICipher, deployment: Deployment, variables: dict[str, str]) -> dict[str, str]:
    """Read by every Sentry SDK. An application with its own DSN gets none of it."""
    if "SENTRY_DSN" in variables:
        return {}
    return {
        "SENTRY_DSN": error_dsn(cipher, deployment.application.id),
        "SENTRY_ENVIRONMENT": deployment.application.environment.name,
        **({"SENTRY_RELEASE": deployment.commit_sha} if deployment.commit_sha else {}),
    }


class DeploymentRun:
    def __init__(
        self,
        uow: IDeploymentsUnitOfWork,
        tools: RunTools,
        deployment: Deployment,
        snapshot: dict[str, dict[str, Any]],
        output: DeploymentLogger,
    ) -> None:
        self._uow = uow
        self._tools = tools
        self._engine = tools.engine
        self.deployment = deployment
        self.application = deployment.application
        self.config = deployment.config
        self.snapshot = snapshot
        self.variables: dict[str, str] = {name: item["value"] for name, item in snapshot.items()}
        self.output = output
        self.stopped: list[str] = []  # previous containers to start again if this deployment fails

    async def use_resources(self) -> None:
        """Resolved now, not from the snapshot: credentials may have been rotated since."""
        await self._wait_for_resources()
        async with self._uow:
            provided = await linked_variables(
                self._uow, self._tools.providers, self._tools.cipher, self.application.id
            )
        for value in provided.values():
            self.output.hide(value)
            if password := urlsplit(value).password:
                self.output.hide(password)
        self.variables = {**provided, **self.variables}  # a variable the user set wins

    async def _wait_for_resources(self) -> None:
        for _ in range(RESOURCE_SECONDS):
            async with self._uow:
                resources = await self._uow.resources.list_used_by(self.application.id)
            if all(item.status is not ResourceStatus.PROVISIONING for item in resources):
                return
            await asyncio.sleep(1)

    async def execute(self) -> None:
        image = await self._resolve_image()
        await self._enter(DeploymentStatus.DEPLOYING)
        await self._start(image)
        await self._enter(DeploymentStatus.HEALTH_CHECK)
        await self._wait_until_healthy()
        await self._go_live()

    async def _load(self) -> Deployment:
        """The stored state. Inside a transaction only."""
        deployment = await self._uow.deployments.get(self.deployment.id)
        if deployment is None:
            raise DeploymentFailed("The deployment was deleted")
        return deployment

    async def _enter(self, status: DeploymentStatus) -> None:
        async with self._uow:
            current = await self._load()
            current.move_to(status)
            current.record_version(
                image=self.deployment.image,
                commit_sha=self.deployment.commit_sha,
                message=self.deployment.commit_message,
            )
            await self._uow.deployments.update(current)
            if status is DeploymentStatus.BUILDING or (
                status is DeploymentStatus.DEPLOYING and current.rollback_of
            ):
                await report(self._uow, current)
            await self._uow.commit()
        self.output.stage = status

    async def is_live(self) -> bool:
        """Once live, the new container must never be undone."""
        async with self._uow:
            return (await self._load()).is_active

    async def finish(self, status: DeploymentStatus, error: str | None = None) -> None:
        await self.output.flush()  # viewers stop reading at the final status
        async with self._uow:
            current = await self._load()
            current.finish(status, error)
            await self._uow.deployments.update(current)
            await report(self._uow, current)
            if status is DeploymentStatus.FAILED:
                title = f"Deployment of {current.application.label} failed"
                link = f"/deployments/{current.id}"
                await emit(self._uow, EventLevel.ERROR, title, error or "", link)
            await self._uow.commit()

    async def _resolve_image(self) -> str:
        if existing := self.deployment.image:
            self.output.write(f"Using existing image {existing}")
            if not await self._engine.has_image(existing):
                if self.config.is_built:
                    raise DeploymentFailed("That image is no longer on this server. Deploy the commit again")
                await self._engine.pull(existing, self.output.write)
            return existing
        if self.config.is_built:
            return await self._build()
        assert self.config.image  # guaranteed by AppConfig
        self.output.write(f"Pulling {self.config.image}")
        await self._engine.pull(self.config.image, self.output.write)
        # Pin what the tag points to now, so a rollback gets this exact image.
        self.deployment.image = await self._engine.pin(self.config.image)
        return self.deployment.image

    async def _build(self) -> str:
        deployment, config = self.deployment, self.config
        async with self._tools.builder.workspace() as workspace:
            await self._enter(DeploymentStatus.CLONING)
            token = None
            url = config.git_url or f"https://github.com/{config.repository}.git"
            if config.source is Source.GITHUB and config.installation_id:
                url = f"https://github.com/{config.repository}.git"
                token = await self._tools.tokens.installation_token(config.installation_id)
                self.output.hide(token)
            ref = deployment.commit_sha or deployment.ref or config.branch
            assert ref  # guaranteed by AppConfig
            self.output.write(f"Fetching {ref} from {url}")
            commit = await workspace.clone(url, ref, token, self.output.write)
            assert commit.sha
            deployment.commit_sha, deployment.commit_message = commit.sha, commit.message
            self.output.write(f"Commit {commit.sha[:7]}")

            await self._enter(DeploymentStatus.BUILDING)
            image = f"{image_repository(self.application.id)}:{deployment.id.value.hex[-10:]}"
            chosen = {name: item for name, item in self.snapshot.items() if item["build"]}
            await workspace.build(
                config,
                image,
                labels={APP_LABEL: str(self.application.id), "autodeploy.commit": commit.sha},
                arguments={name: item["value"] for name, item in chosen.items() if not item["secret"]},
                secrets={name: item["value"] for name, item in chosen.items() if item["secret"]},
                on_line=self.output.write,
            )
        deployment.image = image
        return image

    async def _start(self, image: str) -> None:
        network, container = self.application.environment.network, self.deployment.container
        await self._engine.ensure_network(network)
        await attach_platform(self._engine, network, self._tools.platform)
        await self._engine.remove(container)  # left by an interrupted attempt
        if self.config.strategy is DeployStrategy.RECREATE:
            for name in await previous_containers(self._engine, self.deployment):
                self.output.write(f"Stopping {name}")
                self.stopped.append(name)
                await self._engine.stop(name)
        self.output.write(f"Starting {container}")
        variables = {**error_reporting(self._tools.cipher, self.deployment, self.variables), **self.variables}
        await self._engine.create_application(self.deployment, image, variables)
        await self._engine.start(container)

    async def _wait_until_healthy(self) -> None:
        config = self.config
        started = time.monotonic()
        if not config.port:
            self.output.write(f"No port: the container has to stay up for {STABLE_SECONDS}s")
        else:
            self.output.write(
                f"Waiting up to {config.health_timeout}s for port {config.port}{config.health_path or ''}"
            )
        while True:
            state = await self._engine.health(self.deployment.container, self.application.environment.network)
            if state is None:
                raise DeploymentFailed("The container disappeared")
            if not state.is_running or state.restarts:
                raise DeploymentFailed(f"The container exited with code {state.exit_code}")
            elapsed = time.monotonic() - started
            if not config.port:
                if elapsed >= STABLE_SECONDS:
                    return
            else:
                problem = await self._tools.probe.check(state.address, config.port, config.health_path)
                if not problem:
                    self.output.write(f"Healthy after {elapsed:.0f}s")
                    return
                if elapsed > config.health_timeout:
                    raise DeploymentFailed(f"Not healthy after {config.health_timeout}s: {problem}")
            await asyncio.sleep(1)

    async def _go_live(self) -> None:
        self.output.write("Live")
        await self.output.flush()
        async with self._uow:
            if previous := await self._uow.deployments.get_active(self.application.id):
                previous.make_way_for(self.deployment)
                await self._uow.deployments.update(previous)
            current = await self._load()
            current.move_to(DeploymentStatus.ACTIVE)
            await self._uow.deployments.update(current)
            current.application.report(RuntimeStatus.RUNNING)
            await self._uow.applications.update(current.application)
            await report(self._uow, current)
            await self._uow.commit()
        if await self._tools.routes.sync(self.application.id):
            await asyncio.sleep(DRAIN_SECONDS)
        await _clean_up(self._uow, self._engine, self.deployment)

    async def undo(self) -> None:
        """Remove the new container and bring the previous one back. Never raises: it runs while failing."""
        container = self.deployment.container
        try:
            if await self._engine.exists(container):
                for line in await self._engine.logs(container, 100):
                    self.output.write(f"[container] {line}")
                await self._engine.remove(container)
            for name in self.stopped:
                self.output.write(f"Starting {name} again")
                await self._engine.start(name)
        except Exception as error:
            log.exception("undo failed", deployment_id=str(self.deployment.id))
            self.output.write(f"Cleanup failed: {error}")


async def previous_containers(engine: IContainerEngine, deployment: Deployment) -> list[str]:
    found = await engine.application_containers(deployment.application.id)
    return [item.name for item in found if item.name != deployment.container]


async def _clean_up(uow: IDeploymentsUnitOfWork, engine: IContainerEngine, deployment: Deployment) -> None:
    for name in await previous_containers(engine, deployment):
        await engine.stop(name)
        await engine.remove(name)
    await prune_images(uow, engine, deployment.application.id)


async def prune_images(
    uow: IDeploymentsUnitOfWork, engine: IContainerEngine, application_id: ApplicationID
) -> None:
    """Keep the images of the last deployments for rollback, and remove the rest."""
    kept: list[str] = []
    async with uow:
        for deployment in await uow.deployments.list_with_image(application_id):
            assert deployment.image
            if deployment.image in kept or len(kept) < KEEP_IMAGES or deployment.is_active:
                kept.append(deployment.image)
            else:
                deployment.forget_image()
                await uow.deployments.update(deployment)
        await uow.commit()
    for tag in await engine.application_images(application_id):
        if tag not in kept:
            await engine.remove_image(tag)
