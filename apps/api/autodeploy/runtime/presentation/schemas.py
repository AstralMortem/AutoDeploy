from datetime import datetime

from pydantic import Field

from autodeploy.shared.presentation.http.schemas import Response


class ServerStatus(Response):
    updated_at: datetime
    cpu_count: int
    load_1m: float = Field(description="Load average of the last minute. Compare it with `cpu_count`")
    memory_total: int = Field(description="In bytes")
    memory_used: int = Field(description="In bytes")
    disk_total: int = Field(description="In bytes")
    disk_used: int = Field(description="In bytes")
    uptime_seconds: int
    kernel: str
