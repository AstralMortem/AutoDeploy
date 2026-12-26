from datetime import datetime

from autodeploy.shared.presentation.http.schemas import Response


class ServerStatus(Response):
    updated_at: datetime
    cpu_count: int
    load_1m: float
    memory_total: int
    memory_used: int
    disk_total: int
    disk_used: int
    uptime_seconds: int
    kernel: str
