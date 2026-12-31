from enum import StrEnum


class Source(StrEnum):
    IMAGE = "image"
    GITHUB = "github"
    GIT = "git"


class BuildStrategy(StrEnum):
    DOCKERFILE = "dockerfile"
    STATIC = "static"
    AUTO = "auto"


class DeployStrategy(StrEnum):
    ROLLING = "rolling"
    RECREATE = "recreate"


class RuntimeStatus(StrEnum):
    """Reported by the worker."""

    NONE = "none"
    STARTING = "starting"
    RUNNING = "running"
    CRASHING = "crashing"
    STOPPED = "stopped"


class ControlAction(StrEnum):
    START = "start"
    STOP = "stop"
    RESTART = "restart"
