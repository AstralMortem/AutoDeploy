import os
import shutil
from pathlib import Path

from autodeploy.runtime.core.application.ports import IServerMonitor
from autodeploy.runtime.core.domain.settings import ServerStatus
from autodeploy.shared.core.domain import clock


class HostMonitor(IServerMonitor):
    def __init__(self, data_path: Path) -> None:
        self._data_path = data_path

    def read(self) -> ServerStatus:
        # /proc is not namespaced for these files, so a container reads the host's values.
        lines = Path("/proc/meminfo").read_text().splitlines()
        memory = {
            key: int(rest.split()[0]) * 1024 for key, _, rest in (line.partition(":") for line in lines)
        }
        disk = shutil.disk_usage(self._data_path)
        return ServerStatus(
            updated_at=clock.now(),
            cpu_count=os.cpu_count() or 1,
            load_1m=os.getloadavg()[0],
            memory_total=memory["MemTotal"],
            memory_used=memory["MemTotal"] - memory["MemAvailable"],
            disk_total=disk.total,
            disk_used=disk.used,
            uptime_seconds=int(float(Path("/proc/uptime").read_text().split()[0])),
            kernel=os.uname().release,
        )
