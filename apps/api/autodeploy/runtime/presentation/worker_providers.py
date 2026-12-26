"""Worker only: the API must never reach the container engine (docs/adr.md, decision 4)."""

from autodeploy.resources.presentation.providers import get_providers
from autodeploy.runtime.core.domain.value_objects import PlatformContainer
from autodeploy.runtime.infrastructure.docker import get_docker as get_engine
from autodeploy.shared.infrastructure.config import get_config

__all__ = ["get_engine", "platform_containers"]


def platform_containers() -> list[PlatformContainer]:
    config = get_config()
    result = [PlatformContainer("ad-traefik")]
    if config.worker_container:
        result.insert(0, PlatformContainer(config.worker_container))
    if config.observability:
        result.append(PlatformContainer("obs-alloy", ("alloy",)))
    for provider in get_providers().values():
        result.append(PlatformContainer(provider.container, (provider.host,)))
    return result
