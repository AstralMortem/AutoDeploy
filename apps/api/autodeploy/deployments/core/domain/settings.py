from dataclasses import dataclass
from datetime import datetime

from autodeploy.shared.core.domain.settings import SettingsDocument


@dataclass(slots=True, frozen=True)
class JobClock(SettingsDocument):
    """Until when schedules were followed, so none is missed or repeated when the worker restarts."""

    KEY = "job_clock"

    checked_at: datetime
