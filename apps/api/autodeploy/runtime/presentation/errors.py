from enum import StrEnum

from autodeploy.runtime.core.application.exceptions import RuntimeErrorCode

ERROR_STATUS: dict[StrEnum, int] = {RuntimeErrorCode.CONTAINER_ENGINE_FAILED: 502}
