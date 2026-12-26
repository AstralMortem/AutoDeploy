"""Host status read by the worker and stored for the API, which has no access to the host."""

import os
import shutil
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from autodeploy.core.config import get_config
from autodeploy.core.db import utcnow


class ServerStatus(BaseModel):
    updated_at: datetime
    cpu_count: int
    load_1m: float
    memory_total: int
    memory_used: int
    disk_total: int
    disk_used: int
    uptime_seconds: int
    kernel: str


def read_status() -> ServerStatus:
    # /proc is not namespaced for these files, so a container reads the host's values.
    memory = {
        key: int(rest.split()[0]) * 1024
        for key, _, rest in (line.partition(":") for line in Path("/proc/meminfo").read_text().splitlines())
    }
    # A named volume lives on the Docker data disk, which is the one that fills up.
    disk = shutil.disk_usage(get_config().traefik_dir)
    return ServerStatus(
        updated_at=utcnow(),
        cpu_count=os.cpu_count() or 1,
        load_1m=os.getloadavg()[0],
        memory_total=memory["MemTotal"],
        memory_used=memory["MemTotal"] - memory["MemAvailable"],
        disk_total=disk.total,
        disk_used=disk.used,
        uptime_seconds=int(float(Path("/proc/uptime").read_text().split()[0])),
        kernel=os.uname().release,
    )
