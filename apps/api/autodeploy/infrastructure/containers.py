"""How application containers look, and the jobs that act on them. Worker only."""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import select, update

from autodeploy.core.config import get_config
from autodeploy.core.db import session_scope
from autodeploy.core.jobs import JobContext, job, periodic
from autodeploy.infrastructure.docker import MANAGED, DockerEngine, DockerError, get_docker
from autodeploy.projects.models import Application, Environment
from autodeploy.projects.schemas import AppConfig
from autodeploy.resources.providers import PROVIDERS

if TYPE_CHECKING:
    from autodeploy.deployments.models import Deployment

APP_LABEL = "autodeploy.app_id"


def image_repository(application_id: UUID) -> str:
    return f"autodeploy-app/{application_id.hex[-12:]}"


def _telemetry(deployment: Deployment) -> dict[str, str]:
    """Standard OpenTelemetry settings. Metrics are scraped and logs are read from stdout."""
    if not get_config().observability:
        return {}
    application = deployment.application
    attributes = {
        "deployment.environment": application.environment.name,
        "service.version": deployment.commit_sha or "",
        "autodeploy.app_id": application.id,
        "autodeploy.deployment_id": deployment.id,
    }
    return {
        "OTEL_SERVICE_NAME": application.service_name,
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://alloy:4317",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "grpc",
        "OTEL_TRACES_EXPORTER": "otlp",
        "OTEL_METRICS_EXPORTER": "none",
        "OTEL_LOGS_EXPORTER": "none",
        "OTEL_RESOURCE_ATTRIBUTES": ",".join(f"{key}={value}" for key, value in attributes.items() if value),
    }


def container_spec(
    deployment: Deployment, config: AppConfig, image: str, variables: dict[str, str]
) -> dict[str, Any]:
    application = deployment.application
    environment = {
        **({"PORT": str(config.port)} if config.port else {}),
        **_telemetry(deployment),
        **variables,
    }
    spec: dict[str, Any] = {
        "Image": image,
        "Env": [f"{name}={value}" for name, value in environment.items()],
        "Labels": {
            MANAGED: "true",
            APP_LABEL: str(application.id),
            "autodeploy.deployment_id": str(deployment.id),
            "autodeploy.project": application.environment.project.name,
            "autodeploy.environment": application.environment.name,
            "autodeploy.app": application.name,
            "autodeploy.service": application.service_name,
            **(
                {
                    "autodeploy.metrics.port": str(config.metrics_port),
                    "autodeploy.metrics.path": config.metrics_path,
                }
                if config.metrics_port
                else {}
            ),
        },
        "HostConfig": {
            "NetworkMode": application.environment.network,
            "RestartPolicy": {"Name": "unless-stopped"},
            "Memory": config.memory_mb * 1024**2,
            "MemorySwap": config.memory_mb * 1024**2,  # equal to Memory: no swap
            "NanoCpus": int(config.cpus * 1e9),
            "PidsLimit": 512,
            "CapDrop": ["NET_RAW", "MKNOD", "AUDIT_WRITE"],
            "SecurityOpt": ["no-new-privileges:true"],
            "LogConfig": {"Type": "json-file", "Config": {"max-size": "10m", "max-file": "3"}},
            "Mounts": [
                {"Type": "volume", "Source": application.volume_name(volume.name), "Target": volume.path}
                for volume in config.volumes
            ],
        },
        # shortcut: during a rolling deploy the name resolves to the old and the new container, so
        # app-to-app calls can reach one that is still starting. Public traffic is not affected.
        "NetworkingConfig": {
            "EndpointsConfig": {application.environment.network: {"Aliases": [application.name]}}
        },
    }
    if config.start_command:
        spec["Entrypoint"] = ["sh", "-c", config.start_command]
    return spec


async def attach_platform(docker: DockerEngine, network: str) -> None:
    """Connect the platform containers that have to reach applications, or be reached by them."""
    if worker := get_config().worker_container:
        await docker.connect(network, worker)
    await docker.connect(network, "ad-traefik")
    if get_config().observability:
        await docker.connect(network, "obs-alloy", ["alloy"])
    for provider in PROVIDERS.values():
        await docker.connect(network, provider.container, [provider.host])


async def _app_containers(docker: DockerEngine, application_id: str) -> list[str]:
    return [c["Id"] for c in await docker.containers(f"{APP_LABEL}={application_id}")]


@job("application.control")
async def control(ctx: JobContext) -> None:
    docker = get_docker()
    actions = {"start": docker.start, "stop": docker.stop, "restart": docker.restart}
    for container in await _app_containers(docker, ctx.payload["application_id"]):
        await actions[ctx.payload["action"]](container)
    await report_runtime()


@job("application.logs")
async def logs(ctx: JobContext) -> dict[str, Any]:
    docker = get_docker()
    lines: list[str] = []
    for container in await _app_containers(docker, ctx.payload["application_id"]):
        lines += await docker.logs(container, ctx.payload["tail"])
    return {"lines": sorted(lines)[-ctx.payload["tail"] :]}  # lines start with an ISO timestamp


@job("application.delete")
async def delete(ctx: JobContext) -> None:
    docker = get_docker()
    for container in await _app_containers(docker, ctx.payload["application_id"]):
        await docker.stop(container)
        await docker.remove(container)
    for tag in await docker.image_tags(f"{APP_LABEL}={ctx.payload['application_id']}"):
        await docker.remove_image(tag)
    async with session_scope() as session:
        application = await session.get(Application, UUID(ctx.payload["application_id"]))
        if application is None:
            return
        if ctx.payload["delete_volumes"]:
            for volume in application.volumes:
                await docker.remove_volume(application.volume_name(volume["name"]))
        await session.delete(application)


@job("environment.cleanup")
async def cleanup_environment(ctx: JobContext) -> None:
    await get_docker().remove_network(ctx.payload["network"])


@periodic(30)
async def reconcile_networks() -> None:
    """Recreating a compose container drops the attachments made at runtime; put them back."""
    docker = get_docker()
    existing = await docker.networks()
    async with session_scope() as session:
        environments = (await session.scalars(select(Environment))).all()
    for environment in environments:
        if environment.network in existing:
            try:
                await attach_platform(docker, environment.network)
            except DockerError as error:
                if error.code != 404:  # deleted a moment ago
                    raise


@periodic(15)
async def report_runtime() -> None:
    states = {"running": "running", "created": "starting", "restarting": "crashing"}
    found: dict[str, str] = {}
    for container in await get_docker().containers(APP_LABEL):
        app_id = container["Labels"][APP_LABEL]
        status = states.get(container["State"], "stopped")
        # Two containers during a rolling deploy: the running one counts.
        if found.get(app_id) != "running":
            found[app_id] = status
    async with session_scope() as session:
        rows = (await session.execute(select(Application.id, Application.runtime_status))).all()
        for app_id, old in rows:
            new = found.get(str(app_id), "none")
            if new != old:
                await session.execute(
                    update(Application).where(Application.id == app_id).values(runtime_status=new)
                )
