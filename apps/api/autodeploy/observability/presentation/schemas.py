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
    service: str | None = Field(description="Name of the application or container")
    level: str | None = Field(description="As the application wrote it. Null: none was found")
    text: str
    trace_id: str | None = Field(description="To open with /traces/{trace_id}")


class Trace(Response):
    id: str
    name: str = Field(description="Of its first span", examples=["GET /orders"])
    service: str
    started_at: datetime
    duration_ms: int


class Span(Response):
    id: str
    parent_id: str | None = Field(description="Null: the first one")
    name: str
    service: str
    offset_ms: float = Field(description="From the start of the trace")
    duration_ms: float
    error: bool


class PanelQuery(Response):
    expression: str = Field(
        min_length=1,
        max_length=4000,
        description="PromQL or LogQL, by the panel's `source`. $name is replaced by the value of a variable",
        examples=['sum by (service) (rate(http_requests_total{env=~"$env"}[5m]))'],
    )
    label: str = Field(
        default="",
        max_length=200,
        description="Name of each series. {{name}} is replaced by a label. Empty: all its labels",
        examples=["{{service}}"],
    )
    unit: Unit = Unit.NUMBER
    warn_at: float | None = Field(
        default=None, allow_inf_nan=False, description="Coloured as a warning from here. Null: never"
    )
    critical_at: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Coloured as critical from here. Below `warn_at`: low values are the bad ones",
    )


class Panel(Response):
    title: str = Field(min_length=1, max_length=100)
    kind: PanelKind = PanelKind.LINE
    description: str = Field(default="", max_length=500)
    source: DataSource = DataSource.PROMETHEUS
    width: Annotated[Literal[3, 4, 6, 8, 12], _from_text] = Field(default=6, description="Of 12 columns")
    height: Annotated[Literal[120, 240, 400], _from_text] = Field(default=240, description="In pixels")
    queries: list[PanelQuery] = Field(
        default=[],
        max_length=12,
        description="At least one, unless `kind` is text. A logs panel has exactly one, to Loki",
    )
    text: str = Field(default="", max_length=10_000, description="Markdown, for the kind text")

    def to_domain(self) -> DomainPanel:
        return DomainPanel.from_dict(self.model_dump())


class DashboardVariable(Response):
    # No underscore in front: those names belong to the platform, such as $__rate_interval.
    name: str = Field(
        pattern=r"^[a-z][a-z0-9_]{0,30}$", description="Used as $name in queries", examples=["env"]
    )
    title: str = Field(
        min_length=1, max_length=50, description="Label of the filter", examples=["Environment"]
    )
    kind: VariableKind = Field(
        default=VariableKind.LABEL, description="label: pick from the values of a label. text: type anything"
    )
    source: DataSource = DataSource.PROMETHEUS
    field: str = Field(
        default="",
        pattern=r"^([A-Za-z_][A-Za-z0-9_]{0,99})?$",
        description="The label whose values are offered. Needed for the kind label",
        examples=["env"],
    )
    selector: str = Field(
        default="",
        max_length=500,
        description="Offer only values from these series. Empty: from all",
        examples=['up{job="node"}'],
    )

    def to_domain(self) -> DomainVariable:
        return DomainVariable.from_dict(self.model_dump())


class DashboardContent(Response):
    variables: list[DashboardVariable] = Field(default=[], max_length=10)
    panels: list[Panel] = Field(default=[], max_length=50)

    def to_domain(self) -> DomainContent:
        return DomainContent.from_dict(self.model_dump())


class DashboardIn(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=64,
        description="Members of a project see those that start with its name and a colon",
        examples=["Shop: overview"],
    )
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
    built_in: bool = Field(description="Comes with AutoDeploy and cannot be changed")


class DashboardOut(DashboardSummary):
    content: DashboardContent


class Series(Response):
    label: str
    query: int = Field(description="Index of the query that it comes from")
    points: list[tuple[int, float | None]] = Field(
        description="Pairs of milliseconds since 1970 and the value. Null: a gap"
    )


class TableRow(Response):
    labels: dict[str, str]
    values: list[float | None] = Field(description="One for each query")


class PanelData(Response):
    series: list[Series] = Field(description="For line and stat panels")
    rows: list[TableRow] = Field(description="For tables")
    lines: list[LogLine] = Field(description="For logs panels")
    truncated: bool = Field(description="There was more than fits. Make the query narrower")


class ErrorIssue(Response):
    id: UUID
    application_id: UUID
    application: str
    place: str = Field(description="Project / environment", examples=["Shop / production"])
    title: str
    culprit: str = Field(description="Where in the code")
    level: IssueLevel
    status: IssueStatus
    count: int = Field(description="How often it happened")
    first_seen: datetime
    last_seen: datetime
    release: str | None = Field(description="The one that sent it last")


class ErrorEvent(Response):
    at: datetime
    content: dict[str, Any] = Field(
        description="The report of the Sentry SDK: exception, request, breadcrumbs, tags"
    )


class ErrorIssueDetails(Response):
    issue: ErrorIssue
    events: list[ErrorEvent]

    @classmethod
    def from_dto(cls, dto: IssueDetailsDTO) -> Self:
        events = [ErrorEvent(at=at, content=content) for at, content in dto.events]
        return cls(issue=ErrorIssue.from_dto(dto.issue), events=events)


class ErrorSetup(Response):
    dsn: str = Field(description="For code that runs on this server")
    public_dsn: str | None = Field(description="For code in browsers. Null: the panel has no domain")


class IssueStatusIn(BaseModel):
    status: IssueStatus = Field(description="resolved: opens again when it happens again. ignored: does not")


class RuleContent(Response):
    expression: str = Field(
        min_length=1,
        max_length=4000,
        description="PromQL or LogQL that gives numbers. Each series is checked on its own",
        examples=['sum by (service) (rate(http_requests_total{status=~"5.."}[5m]))'],
    )
    threshold: float = Field(allow_inf_nan=False, description="In the unit of the query")
    source: DataSource = DataSource.PROMETHEUS
    above: bool = Field(
        default=True, description="True: values above the threshold are bad. False: values below it"
    )
    minutes: int = Field(
        default=5,
        ge=0,
        le=1440,
        description="How long a value has to be bad before an alert is sent. 0: at once",
    )
    severity: Severity = Severity.WARNING
    unit: Unit = Field(default=Unit.NUMBER, description="How values are written in messages")
    description: str = Field(
        default="", max_length=500, description="What to do about it. Part of the message"
    )


class AlertRuleIn(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=100,
        description="Members of a project see those that start with its name and a colon",
        examples=["Shop: too many errors"],
    )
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
    label: str = Field(description="Labels of the series")
    value: float
    since: datetime = Field(description="When the value became bad")
    firing: bool = Field(description="False: not for long enough yet")


class AlertRuleOut(Response):
    id: UUID
    name: str
    enabled: bool
    content: RuleContent
    status: RuleStatus
    error: str = Field(description="Why the query does not work. Empty: it does")
    breaches: list[Breach] = Field(description="Series over the limit, 20 at most")


class AlertRules(Response):
    checked_at: datetime | None = Field(description="Null: not checked yet")
    rules: list[AlertRuleOut]
