"""Import and export of dashboards and alert rules: recognises a file, and writes the other formats."""

import json
import re
from math import inf
from typing import Any, Literal, Self

import yaml
from pydantic import BaseModel, Field, ValidationError

from autodeploy.observability.core.application.exceptions import InvalidImport
from autodeploy.observability.core.application.queries import AlertRuleDTO, DashboardResultDTO
from autodeploy.observability.core.domain.enums import DataSource
from autodeploy.observability.presentation import grafana
from autodeploy.observability.presentation.grafana import Note, items, mapping, text
from autodeploy.observability.presentation.schemas import (
    AlertRuleIn,
    DashboardContent,
    DashboardIn,
    RuleContent,
)
from autodeploy.shared.presentation.http.schemas import Response

MAX_YAML = 512 * 1024  # it is slow to read; large dashboards are JSON
MAX_EXPANDED = 3_000_000  # as much as a JSON file may have
DashboardFormat = Literal["autodeploy", "grafana"]
RuleFormat = Literal["autodeploy", "grafana", "prometheus"]


class _Dumper(yaml.SafeDumper):
    """Long queries stay readable, and the same value twice is written twice."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def _represent_text(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|" if "\n" in value else None)


_Dumper.add_representer(str, _represent_text)


def to_yaml(data: dict[str, Any], comments: list[str] | None = None) -> str:
    head = "".join(f"# {line}\n" for comment in comments or [] for line in comment.splitlines())
    return head + yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000)


def ensure_small(data: Any) -> None:
    """A few aliases of aliases become gigabytes once they are written out."""
    sizes: dict[int, float] = {}

    def size(value: Any) -> float:
        if not isinstance(value, dict | list):
            return len(value) if isinstance(value, str) else 1
        if id(value) not in sizes:
            sizes[id(value)] = inf  # what contains itself
            parts = value if isinstance(value, list) else [*value, *value.values()]
            sizes[id(value)] = 1 + sum(size(part) for part in parts)
        return sizes[id(value)]

    if size(data) > MAX_EXPANDED:
        raise yaml.YAMLError("its aliases repeat too much")


def read(content: str) -> Any:
    """JSON or YAML. YAML can hold JSON too, but is far slower."""
    try:
        return json.loads(content)
    except ValueError, RecursionError:
        pass
    if len(content) > MAX_YAML:
        raise InvalidImport(f"This is not valid JSON, and too large for YAML ({MAX_YAML // 1024} KB)")
    try:
        data = yaml.safe_load(content)
        ensure_small(data)
        return data
    except (yaml.YAMLError, RecursionError, ValueError) as error:
        raise InvalidImport(f"This is neither valid JSON nor YAML: {error}") from None


class ImportIn(BaseModel):
    content: str = Field(min_length=1, max_length=3_000_000, description="The file as text: JSON or YAML")


class MonitoringImport(Response):
    """What a file becomes here. Nothing is saved: create the dashboards and rules with their endpoints,
    or put `yaml` into an autodeploy.yaml."""

    dashboards: list[DashboardIn]
    rules: list[AlertRuleIn]
    notes: list[str] = Field(description="What could not be translated, or has to be checked")
    yaml: str = Field(description="The same as a part of an autodeploy.yaml")

    @classmethod
    def read(cls, content: str) -> Self:
        notes: dict[str, None] = {}  # each once, in order
        dashboards, rules = _convert(read(content), notes.setdefault)
        return cls(
            dashboards=dashboards,
            rules=rules,
            notes=list(notes),
            yaml=to_yaml(monitoring_dict(dashboards, rules)) if dashboards or rules else "",
        )


def _convert(data: Any, note: Note) -> tuple[list[DashboardIn], list[AlertRuleIn]]:
    if isinstance(data, list):
        rules = items(data)
        if rules and all("condition" in rule and "data" in rule for rule in rules):
            return [], grafana.import_rules(rules, note)  # Grafana's API
        dashboards = [item for item in rules if "panels" in item or "dashboard" in item]
        if dashboards:
            return [result for item in dashboards for result in grafana.import_dashboard(item, note)], []
    data = mapping(data)
    if data.get("kind") == "PrometheusRule":
        data = mapping(data.get("spec"))
    if groups := items(data.get("groups")):
        rules = [rule for group in groups for rule in items(group.get("rules"))]
        ours = [rule for rule in rules if "data" in rule]
        others = [rule for rule in rules if "expr" in rule]
        return [], grafana.import_rules(ours, note) + _import_prometheus(others, note)
    if {"panels", "rows", "dashboard", "spec"} & data.keys():
        return grafana.import_dashboard(data, note), []
    if {"dashboards", "alerts"} & data.keys():
        return _import_own(data, note)
    if {"contactPoints", "policies", "muteTimes", "receivers", "route"} & data.keys():
        note("Channels for notifications are not imported. Add them under Alerts > Configuration")
        return [], []
    raise InvalidImport(
        "This is not a dashboard or alert rules of Grafana, a rule file of Prometheus, or an autodeploy.yaml"
    )


def _import_own(data: dict[str, Any], note: Note) -> tuple[list[DashboardIn], list[AlertRuleIn]]:
    if "$project" in json.dumps(data, default=str):
        note("$project is only filled in when a project is created from the file. Replace it")
    try:
        dashboards = [
            DashboardIn(
                name=name,
                description=text(item.pop("description", "")),
                content=DashboardContent.model_validate(item, extra="forbid"),
            )
            for name, item in (
                (str(key), dict(mapping(v))) for key, v in mapping(data.get("dashboards")).items()
            )
        ]
        rules = [
            AlertRuleIn(
                name=name,
                enabled=item.pop("enabled", True),
                content=RuleContent.model_validate(item, extra="forbid"),
            )
            for name, item in ((str(key), dict(mapping(v))) for key, v in mapping(data.get("alerts")).items())
        ]
    except ValidationError as error:
        first = error.errors()[0]
        raise InvalidImport(f"{'.'.join(map(str, first['loc']))}: {first['msg']}") from None
    return dashboards, rules


def _import_prometheus(found: list[dict[str, Any]], note: Note) -> list[AlertRuleIn]:
    result = []
    for item in found:
        name = text(item.get("alert"))[:100]
        if not name:
            note(f"{text(item.get('record')) or 'A rule'}: left out, only rules for alerts are imported")
            continue
        content = _split(text(item.get("expr")))
        if content is None:
            note(f"{name}: its message says 1 instead of the value, as its condition has several parts")
            # One series for each that the condition returns, which is when Prometheus alerts.
            content = {"expression": f"count without () ({text(item.get('expr'))})", "threshold": 0}
        source = DataSource.LOKI if grafana.looks_like_loki(content["expression"]) else DataSource.PROMETHEUS
        content |= {"source": source, "minutes": grafana.minutes(item.get("for")), **grafana.rule_texts(item)}
        try:
            result.append(AlertRuleIn.model_validate({"name": name, "content": content}))
        except ValidationError as error:
            note(f"{name}: left out, {error.errors()[0]['msg']}")
    return result


def _split(expression: str) -> dict[str, Any] | None:
    """`query > 5` into query and limit. None when there is more to it than that."""
    hidden = re.sub(r'"(?:\\.|[^"\\])*"|`[^`]*`|\'(?:\\.|[^\'\\])*\'', lambda m: "_" * len(m[0]), expression)
    outer, depth = "", 0
    for char in hidden:
        depth -= char in ")]}"
        outer += "_" if depth else char
        depth += char in "([{"
    operators = list(re.finditer(r"[<>=!]=|[<>]|\b(?:and|or|unless)\b", outer, re.IGNORECASE))
    if len(operators) != 1 or operators[0][0] not in ("<", ">"):
        return None
    limit = grafana.number(expression[operators[0].end() :])
    if limit is None:
        return None
    query = expression[: operators[0].start()].strip()
    return {"expression": query, "threshold": limit, "above": operators[0][0] == ">"}


# --- out ---


def monitoring_dict(dashboards: list[DashboardIn], rules: list[AlertRuleIn]) -> dict[str, Any]:
    """The part of an autodeploy.yaml. Defaults are left out."""
    result: dict[str, Any] = {}
    if dashboards:
        result["dashboards"] = {
            item.name: {
                **({"description": item.description} if item.description else {}),
                **item.content.model_dump(mode="json", exclude_defaults=True),
            }
            for item in dashboards
        }
    if rules:
        result["alerts"] = {
            item.name: {
                **({} if item.enabled else {"enabled": False}),
                **item.content.model_dump(mode="json", exclude_defaults=True),
            }
            for item in rules
        }
    return result


def export_dashboard(dashboard: DashboardResultDTO, format: DashboardFormat) -> str:
    if format == "grafana":
        return json.dumps(grafana.export_dashboard(dashboard), indent=2, ensure_ascii=False)
    return to_yaml(monitoring_dict([dashboard_in(dashboard)], []))


def dashboard_in(dashboard: DashboardResultDTO) -> DashboardIn:
    content = DashboardContent.model_validate(dashboard.content.to_dict())
    return DashboardIn(name=dashboard.name, description=dashboard.description, content=content)


def rule_in(rule: AlertRuleDTO) -> AlertRuleIn:
    content = RuleContent.model_validate(rule.content.to_dict())
    return AlertRuleIn(name=rule.name, enabled=rule.enabled, content=content)


def export_rules(rules: list[AlertRuleDTO], format: RuleFormat) -> str:
    if format == "grafana":
        return to_yaml(
            grafana.export_rules(rules),
            ["The ids of the data sources in Grafana have to be prometheus and loki."],
        )
    if format == "autodeploy":
        return to_yaml(monitoring_dict([], [rule_in(rule) for rule in rules]))
    left_out = [
        rule.name for rule in rules if rule.content.source is not DataSource.PROMETHEUS or not rule.enabled
    ]
    comments = [f"Left out, turned off or a query to Loki: {', '.join(left_out)}"] if left_out else []
    exported = [_prometheus_rule(rule) for rule in rules if rule.name not in left_out]
    return to_yaml({"groups": [{"name": "autodeploy", "rules": exported}]}, comments)


def _prometheus_rule(rule: AlertRuleDTO) -> dict[str, Any]:
    content = rule.content
    # Prometheus has no variables; $__range is the last hour when a rule is checked.
    query = content.expression.replace("$__range", "1h")
    query = re.sub(r"\$__(rate_)?interval\b", "1m", query)
    return {
        "alert": rule.name,
        "expr": f"({query}) {'>' if content.above else '<'} {content.threshold:.15g}",
        "for": f"{content.minutes}m",
        "labels": {"severity": content.severity.value},
        "annotations": {"description": content.description},
    }
