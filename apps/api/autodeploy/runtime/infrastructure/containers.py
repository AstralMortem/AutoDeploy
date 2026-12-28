"""How application containers look."""

from typing import Any

from autodeploy.deployments.core.domain.entities import Deployment
from autodeploy.runtime.core.domain.labels import APP_LABEL, JOB_LABEL, MANAGED


def _telemetry(deployment: Deployment) -> dict[str, str]:
    """Standard OpenTelemetry settings. Metrics are scraped and logs are read from stdout."""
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
    deployment: Deployment, image: str, variables: dict[str, str], *, observability: bool
) -> dict[str, Any]:
    application, config = deployment.application, deployment.config
    environment = {
        **({"PORT": str(config.port)} if config.port else {}),
        **(_telemetry(deployment) if observability else {}),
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


def job_spec(
    deployment: Deployment, image: str, variables: dict[str, str], command: str, *, observability: bool
) -> dict[str, Any]:
    """Like the application itself, but it runs once and nobody can find it by the application's name."""
    spec = container_spec(deployment, image, variables, observability=observability)
    del spec["NetworkingConfig"]
    # Not just left out: it would come back from the image, where builds put it too.
    spec["Labels"][APP_LABEL] = ""
    spec["Labels"][JOB_LABEL] = str(deployment.application.id)
    spec["HostConfig"]["RestartPolicy"] = {"Name": "no"}
    spec["Entrypoint"] = ["sh", "-c", command]
    return spec
