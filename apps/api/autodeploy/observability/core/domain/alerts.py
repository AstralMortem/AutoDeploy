"""Alert rules: a query that is run every minute, and a limit for its values."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

from autodeploy.observability.core.domain.enums import DataSource, RuleStatus, Severity, Unit
from autodeploy.observability.core.domain.ids import AlertRuleID
from autodeploy.shared.core.domain import clock
from autodeploy.shared.core.domain.entities import IDEntity
from autodeploy.shared.core.domain.settings import SettingsDocument
from autodeploy.shared.core.domain.value_objects import ValueObject

MAX_BREACHES = 20  # of one rule: a query without a filter must not send hundreds of messages


@dataclass(slots=True, frozen=True)
class RuleContent(ValueObject):
    expression: str
    threshold: float
    source: DataSource = DataSource.PROMETHEUS
    above: bool = True  # False: values below the threshold are the bad ones
    minutes: int = 5  # how long, before anybody is told
    severity: Severity = Severity.WARNING
    unit: Unit = Unit.NUMBER
    description: str = ""  # what to do about it

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RuleContent:
        return cls(
            **{
                **data,
                "source": DataSource(data["source"]),
                "severity": Severity(data["severity"]),
                "unit": Unit(data["unit"]),
            }
        )

    def to_dict(self) -> dict[str, Any]:
        """Enums are strings, so this is plain JSON."""
        return asdict(self)

    def is_bad(self, value: float) -> bool:
        return value > self.threshold if self.above else value < self.threshold

    @property
    def _duration(self) -> str:
        return f" for {self.minutes} min" if self.minutes else ""

    def explain(self, value: float) -> str:
        if self.unit is Unit.STATE:
            return f"{format_value(value, self.unit)}{self._duration}. {self.description}".strip()
        limit = f"{'above' if self.above else 'below'} {format_value(self.threshold, self.unit)}"
        return f"{format_value(value, self.unit)}, {limit}{self._duration}. {self.description}".strip()


@dataclass(slots=True, eq=False)
class AlertRule(IDEntity[AlertRuleID]):
    name: str
    enabled: bool
    content: RuleContent
    created_at: datetime

    @classmethod
    def create(cls, *, name: str, enabled: bool, content: RuleContent) -> AlertRule:
        return cls(id=AlertRuleID(), name=name, enabled=enabled, content=content, created_at=clock.now())

    def change(self, *, name: str, enabled: bool, content: RuleContent) -> None:
        self.name, self.enabled, self.content = name, enabled, content


@dataclass(slots=True, frozen=True)
class Breach:
    """A series over the limit."""

    key: str  # of its alert, within the rule
    label: str
    value: float
    since: datetime
    firing: bool


@dataclass(slots=True, frozen=True)
class RuleState:
    error: str = ""
    breaches: list[Breach] = field(default_factory=list)

    @property
    def status(self) -> RuleStatus:
        if self.error:
            return RuleStatus.FAILED
        if any(breach.firing for breach in self.breaches):
            return RuleStatus.FIRING
        return RuleStatus.PENDING if self.breaches else RuleStatus.OK

    def next(
        self, content: RuleContent, rows: Sequence[tuple[Mapping[str, str], float]], now: datetime
    ) -> RuleState:
        """What the newest values make of it."""
        known = {breach.key: breach.since for breach in self.breaches}
        breaches = []
        for labels, value in rows:
            if content.is_bad(value):
                key = hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()[:16]
                since = known.get(key, now)
                firing = now - since >= timedelta(minutes=content.minutes)
                ordered = sorted(labels.items(), key=lambda item: (item[0] != "service", item[0]))
                label = ", ".join(text for _, text in ordered)[:120]
                breaches.append(Breach(key, label, value, since, firing))
        # Known ones first, so that the alerts over the maximum do not take turns.
        breaches.sort(key=lambda breach: (breach.key not in known, breach.label))
        return RuleState(breaches=breaches[:MAX_BREACHES])


@dataclass(slots=True, frozen=True)
class RuleStates(SettingsDocument):
    """What the worker found at the last check. Only it writes this."""

    KEY = "alert_rule_states"

    checked_at: datetime | None = None
    failing_since: datetime | None = None  # the stack does not answer
    rules: dict[str, RuleState] = field(default_factory=dict)


def format_value(value: float, unit: Unit) -> str:
    match unit:
        case Unit.PERCENT:
            return f"{value:.4g}%"
        case Unit.RATIO:
            return f"{value * 100:.4g}%"
        case Unit.SECONDS:
            return f"{value:.3g} s"
        case Unit.STATE:
            return "Up" if value >= 1 else "Down"
        case Unit.BYTES | Unit.BYTES_PER_SECOND:
            size, name = value, "B"
            for name in ("B", "KB", "MB", "GB", "TB"):
                if abs(size) < 1024 or name == "TB":
                    break
                size /= 1024
            return f"{size:.4g} {name}{'/s' if unit is Unit.BYTES_PER_SECOND else ''}"
        case _:
            return f"{value:.3g}" if abs(value) < 1 else f"{round(value, 2):,.12g}"
