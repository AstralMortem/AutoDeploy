from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, Field

from autodeploy.observability.core.application.commands import (
    CreateDashboardCommand,
    SaveAlertRuleCommand,
    UpdateDashboardCommand,
)
from autodeploy.observability.core.application.queries import IssueDetailsDTO
from autodeploy.observability.core.domain.alerts import RuleContent as DomainRuleContent
from autodeploy.observability.core.domain.enums import (
    DataSource,
    IssueLevel,
    IssueStatus,
    PanelKind,
    RuleStatus,
    Severity,
    Unit,
    VariableKind,
)
from autodeploy.observability.core.domain.ids import AlertRuleID, DashboardID
from autodeploy.observability.core.domain.value_objects import DashboardContent as DomainContent
from autodeploy.observability.core.domain.value_objects import DashboardVariable as DomainVariable
from autodeploy.observability.core.domain.value_objects import Panel as DomainPanel
from autodeploy.shared.presentation.http.schemas import Response

# A file (autodeploy.yaml) has only strings, and Literal does not convert them.
_from_text = BeforeValidator(lambda v: int(v) if isinstance(v, str) and v.isdecimal() else v)


class Status(Response):
    enabled: bool


class LogLine(Response):
    at: datetime
    service: str | None
    level: str | None
    text: str
    trace_id: str | None


class Trace(Response):
    id: str
    name: str
    service: str
    started_at: datetime
    duration_ms: int


class Span(Response):
    id: str
    parent_id: str | None
    name: str
    service: str
    offset_ms: float
    duration_ms: float
    error: bool


class PanelQuery(Response):
    expression: str = Field(min_length=1, max_length=4000)
    label: str = Field(default="", max_length=200)
    unit: Unit = Unit.NUMBER
    warn_at: float | None = Field(default=None, allow_inf_nan=False)
    critical_at: float | None = Field(default=None, allow_inf_nan=False)


class Panel(Response):
    title: str = Field(min_length=1, max_length=100)
    kind: PanelKind = PanelKind.LINE
    description: str = Field(default="", max_length=500)
    source: DataSource = DataSource.PROMETHEUS
    width: Annotated[Literal[3, 4, 6, 8, 12], _from_text] = 6
    height: Annotated[Literal[120, 240, 400], _from_text] = 240
    queries: list[PanelQuery] = Field(default=[], max_length=12)
    text: str = Field(default="", max_length=10_000)

    def to_domain(self) -> DomainPanel:
        return DomainPanel.from_dict(self.model_dump())


class DashboardVariable(Response):
    # No underscore in front: those names belong to the platform, such as $__rate_interval.
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    title: str = Field(min_length=1, max_length=50)
    kind: VariableKind = VariableKind.LABEL
    source: DataSource = DataSource.PROMETHEUS
    field: str = Field(default="", pattern=r"^([A-Za-z_][A-Za-z0-9_]{0,99})?$")
    selector: str = Field(default="", max_length=500)

    def to_domain(self) -> DomainVariable:
        return DomainVariable.from_dict(self.model_dump())


class DashboardContent(Response):
    variables: list[DashboardVariable] = Field(default=[], max_length=10)
    panels: list[Panel] = Field(default=[], max_length=50)

    def to_domain(self) -> DomainContent:
        return DomainContent.from_dict(self.model_dump())


class DashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=500)
    content: DashboardContent = DashboardContent()

    def to_create(self) -> CreateDashboardCommand:
        return CreateDashboardCommand(
            name=self.name, description=self.description, content=self.content.to_domain()
        )

    def to_update(self, dashboard_id: UUID) -> UpdateDashboardCommand:
        return UpdateDashboardCommand(
            dashboard_id=DashboardID(dashboard_id),
            name=self.name,
            description=self.description,
            content=self.content.to_domain(),
        )


class DashboardSummary(Response):
    id: UUID
    name: str
    description: str
    built_in: bool


class DashboardOut(DashboardSummary):
    content: DashboardContent


class Series(Response):
    label: str
    query: int
    points: list[tuple[int, float | None]]


class TableRow(Response):
    labels: dict[str, str]
    values: list[float | None]


class PanelData(Response):
    series: list[Series]
    rows: list[TableRow]
    lines: list[LogLine]
    truncated: bool


class ErrorIssue(Response):
    id: UUID
    application_id: UUID
    application: str
    place: str
    title: str
    culprit: str
    level: IssueLevel
    status: IssueStatus
    count: int
    first_seen: datetime
    last_seen: datetime
    release: str | None


class ErrorEvent(Response):
    at: datetime
    content: dict[str, Any]


class ErrorIssueDetails(Response):
    issue: ErrorIssue
    events: list[ErrorEvent]

    @classmethod
    def from_dto(cls, dto: IssueDetailsDTO) -> Self:
        events = [ErrorEvent(at=at, content=content) for at, content in dto.events]
        return cls(issue=ErrorIssue.from_dto(dto.issue), events=events)


class ErrorSetup(Response):
    dsn: str
    public_dsn: str | None


class IssueStatusIn(BaseModel):
    status: IssueStatus


class RuleContent(Response):
    expression: str = Field(min_length=1, max_length=4000)
    threshold: float = Field(allow_inf_nan=False)
    source: DataSource = DataSource.PROMETHEUS
    above: bool = True
    minutes: int = Field(default=5, ge=0, le=1440)
    severity: Severity = Severity.WARNING
    unit: Unit = Unit.NUMBER
    description: str = Field(default="", max_length=500)


class AlertRuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    enabled: bool = True
    content: RuleContent

    def to_dto(self, id: UUID | None) -> SaveAlertRuleCommand:
        return SaveAlertRuleCommand(
            rule_id=AlertRuleID(id) if id else None,
            name=self.name,
            enabled=self.enabled,
            content=DomainRuleContent.from_dict(self.content.model_dump()),
        )


class Breach(Response):
    label: str
    value: float
    since: datetime
    firing: bool


class AlertRuleOut(Response):
    id: UUID
    name: str
    enabled: bool
    content: RuleContent
    status: RuleStatus
    error: str
    breaches: list[Breach]


class AlertRules(Response):
    checked_at: datetime | None
    rules: list[AlertRuleOut]
