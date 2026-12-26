from dataclasses import dataclass

from autodeploy.shared.core.domain.value_objects import UuidVO


@dataclass(slots=True, frozen=True)
class DashboardID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class AlertRuleID(UuidVO):
    pass


@dataclass(slots=True, frozen=True)
class IssueID(UuidVO):
    pass
