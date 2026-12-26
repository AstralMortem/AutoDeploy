from dataclasses import dataclass
from datetime import datetime

from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class ServerStatus(SettingsDocument):
    """Written by the worker, read by the API, which has no access to the host."""

    KEY = "server_status"

    updated_at: datetime
    cpu_count: int
    load_1m: float
    memory_total: int
    memory_used: int
    disk_total: int
    disk_used: int
    uptime_seconds: int
    kernel: str
