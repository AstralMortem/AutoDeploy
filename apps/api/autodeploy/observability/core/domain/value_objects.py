from dataclasses import asdict, dataclass
from typing import Any

from autodeploy.observability.core.domain.enums import DataSource, PanelKind, Unit, VariableKind
from autodeploy.shared.core.domain.value_objects import ValueObject


@dataclass(slots=True, frozen=True)
class PanelQuery:
    expression: str  # PromQL or LogQL. $name is replaced by the value of a variable
    label: str = ""  # {{name}} is replaced by a label of the series
    unit: Unit = Unit.NUMBER
    # Colours the value. critical_at below warn_at: low values are the bad ones.
    warn_at: float | None = None
    critical_at: float | None = None


@dataclass(slots=True, frozen=True)
class Panel(ValueObject):
    title: str
    kind: PanelKind = PanelKind.LINE
    description: str = ""
    source: DataSource = DataSource.PROMETHEUS
    width: int = 6  # of 12 columns
    height: int = 240  # pixels
    queries: tuple[PanelQuery, ...] = ()
    text: str = ""

    def validate(self) -> None:
        if self.kind is PanelKind.TEXT:
            return
        if not self.queries:
            raise ValueError(f"{self.title}: add a query")
        if self.kind is PanelKind.LOGS and (self.source is not DataSource.LOKI or len(self.queries) > 1):
            raise ValueError(f"{self.title}: a logs panel has one query, to Loki")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Panel:
        queries = tuple(PanelQuery(**{**item, "unit": Unit(item["unit"])}) for item in data["queries"])
        return cls(
            **{
                **data,
                "kind": PanelKind(data["kind"]),
                "source": DataSource(data["source"]),
                "queries": queries,
            }
        )


@dataclass(slots=True, frozen=True)
class DashboardVariable(ValueObject):
    name: str
    title: str
    kind: VariableKind = VariableKind.LABEL
    source: DataSource = DataSource.PROMETHEUS
    field: str = ""  # the label whose values are offered
    selector: str = ""  # only from these series; empty: all

    def validate(self) -> None:
        if self.kind is VariableKind.LABEL and not self.field:
            raise ValueError(f"variable {self.name}: enter the label to read values from")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DashboardVariable:
        return cls(**{**data, "kind": VariableKind(data["kind"]), "source": DataSource(data["source"])})


@dataclass(slots=True, frozen=True)
class DashboardContent(ValueObject):
    variables: tuple[DashboardVariable, ...] = ()
    panels: tuple[Panel, ...] = ()

    def validate(self) -> None:
        names = [variable.name for variable in self.variables]
        if len(set(names)) != len(names):
            raise ValueError("variable names must be unique")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DashboardContent:
        return cls(
            variables=tuple(DashboardVariable.from_dict(item) for item in data["variables"]),
            panels=tuple(Panel.from_dict(item) for item in data["panels"]),
        )

    def to_dict(self) -> dict[str, Any]:
        """Enums are strings, so this is plain JSON."""
        return asdict(self)
