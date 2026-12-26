from collections.abc import Sequence

from autodeploy.runtime.core.application.ports import IContainerEngine
from autodeploy.runtime.core.domain.value_objects import PlatformContainer


async def attach_platform(
    engine: IContainerEngine, network: str, platform: Sequence[PlatformContainer]
) -> None:
    for container in platform:
        await engine.connect(network, container.name, list(container.aliases))
