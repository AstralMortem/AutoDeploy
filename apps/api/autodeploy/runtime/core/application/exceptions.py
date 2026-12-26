from enum import StrEnum, auto

from autodeploy.shared.core.application.exceptions import UpstreamFailed


class RuntimeErrorCode(StrEnum):
    CONTAINER_ENGINE_FAILED = auto()


class ContainerEngineFailed(UpstreamFailed):
    code: StrEnum = RuntimeErrorCode.CONTAINER_ENGINE_FAILED

    def __init__(self, msg: str, status: int) -> None:
        super().__init__(msg)
        self.status = status  # HTTP status of the engine's answer
