from pydantic import BaseModel


class ServiceStatus(BaseModel):
    installed: bool = False
    healthy: bool = False
    error: str | None = None


class ServicesStatus(BaseModel):
    """Written by the worker, read by the API."""

    services: dict[str, ServiceStatus]
