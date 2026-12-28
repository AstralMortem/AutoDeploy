"""Dashboards and alert rules of Grafana, from and to ours. Text only: nothing is saved or queried here.

Files come from anywhere, so every value is checked before it is used, and whatever has no equivalent
becomes a note for the user.
"""

import math
import re
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from autodeploy.observability.core.application.queries import AlertRuleDTO, DashboardResultDTO
from autodeploy.observability.core.domain.enums import DataSource, PanelKind, Severity, Unit, VariableKind
from autodeploy.observability.core.domain.value_objects import DashboardVariable as DomainVariable
from autodeploy.observability.core.domain.value_objects import Panel as DomainPanel
from autodeploy.observability.core.domain.value_objects import PanelQuery as DomainQuery
from autodeploy.observability.presentation.schemas import AlertRuleIn, DashboardIn, DashboardVariable, Panel
from autodeploy.shared.core.domain.exceptions import DomainError

type Note = Callable[[str], None]

MAX_PANELS, MAX_VARIABLES, MAX_QUERIES = 50, 10, 12
ROW = 30  # pixels of one row in Grafana's grid

_KINDS = {
    **dict.fromkeys(("timeseries", "graph", "barchart", "trend"), PanelKind.LINE),
    **dict.fromkeys(("stat", "singlestat", "gauge", "bargauge", "piechart"), PanelKind.STAT),
    **dict.fromkeys(("table", "table-old"), PanelKind.TABLE),
    "logs": PanelKind.LOGS,
    "text": PanelKind.TEXT,
}
_AS_LINES = {"heatmap", "histogram", "state-timeline", "status-history", "xychart"}
_UNITS = {
    "percent": Unit.PERCENT,
    "percentunit": Unit.RATIO,
    **dict.fromkeys(("bytes", "decbytes"), Unit.BYTES),
    **dict.fromkeys(("Bps", "binBps", "decBps"), Unit.BYTES_PER_SECOND),
    "s": Unit.SECONDS,
}
# Only a suffix or a way to write a number, so nothing is lost.
_PLAIN = {"", "none", "short", "sishort", "locale", "string", "reqps", "ops", "cps", "rps", "wps", "logs"}
_GRAFANA_UNITS = {
    Unit.NUMBER: "short",
    Unit.PERCENT: "percent",
    Unit.RATIO: "percentunit",
    Unit.BYTES: "bytes",
    Unit.BYTES_PER_SECOND: "binBps",
    Unit.SECONDS: "s",
    Unit.STATE: "short",
}
_REFERENCE = re.compile(
    r"\$\{([A-Za-z_]\w*)(?::[^}]*)?\}|\[\[([A-Za-z_]\w*)(?::[^\]]*)?\]\]|\$([A-Za-z_]\w*)"
)
_STRING = re.compile(r'("(?:\\.|[^"\\])*"|`[^`]*`|\'(?:\\.|[^\'\\])*\')')
_BUILT_IN = {
    "__rate_interval": "$__rate_interval",
    "__interval": "$__interval",
    "__auto": "$__interval",
    "__range": "$__range",
}
# Ours match any number of values, which only a regular expression can.
_TO_REGEX = {"=": "=~", "!=": "!~", "|=": "|~"}


def text(value: Any) -> str:
    """Only what is written as one value. Never the text of a nested structure."""
    return str(value).strip() if isinstance(value, str | int | float) else ""


def items(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def number(value: Any) -> float | None:
    try:
        result = float(value)
    except TypeError, ValueError:
        return None
    return result if math.isfinite(result) else None


def looks_like_loki(expression: str) -> bool:
    """A selector without a metric in front, or a function that only Loki has."""
    bare = _STRING.sub("_", expression)
    return bool(re.search(r"(?:^|[^\w:\s])\s*\{(?![^}]*__name__)|\bbytes_(?:rate|over_time)\s*\(", bare))


def _source(datasource: Any, known: dict[str, str]) -> DataSource | str:
    """The name of its kind when it is one we do not have."""
    kind = text(mapping(datasource).get("type"))
    name = text(datasource) or text(mapping(datasource).get("uid"))
    if match := _REFERENCE.fullmatch(name):
        kind = kind or known.get(match[1] or match[2] or match[3], "")
    if "loki" in (kind or name).lower():
        return DataSource.LOKI
    if not kind or re.search("prometheus|mimir|cortex|thanos|victoriametrics", kind.lower()):
        return DataSource.PROMETHEUS
    return "" if kind in ("datasource", "mixed") else kind


class _Variables:
    """Template variables. Queries use them inside strings; elsewhere ours would break the query, so there
    the value chosen in the file is written into it."""

    def __init__(self, found: list[dict[str, Any]], known: dict[str, str], note: Note) -> None:
        self._note = note
        self._names: dict[str, str] = {}
        self._fixed: dict[str, str] = {}
        self._result: dict[str, dict[str, Any]] = {}
        self._used: set[str] = set()
        self._intervals = {text(item.get("name")) for item in found if item.get("type") == "interval"}
        for item in found:
            name, kind = text(item.get("name")), text(item.get("type"))
            if kind == "datasource" or not name:
                continue
            if kind in ("adhoc", "groupby", "switch"):
                note(f"${name}: variables of the kind {kind} are left out")
                continue
            if value := self._chosen(item, kind):
                self._fixed[name] = value
            if kind == "constant":
                continue
            self._names[name] = own = self._own_name(name)
            title = text(item.get("label")) or name
            self._result[name] = {"name": own, "title": title[:50], **self._values(item, kind, name, known)}

    def _own_name(self, name: str) -> str:
        base = re.sub(r"[^a-z0-9_]", "_", name.lower()).lstrip("0123456789_")[:28] or "variable"
        own, count = base, 2
        while own in self._names.values():
            own, count = f"{base}_{count}", count + 1
        return own

    def _chosen(self, item: dict[str, Any], kind: str) -> str:
        query = text(item.get("query"))
        if kind == "constant":
            return query
        value = mapping(item.get("current")).get("value")
        value = text(value[0] if isinstance(value, list) and value else value)
        if (not value or "$__" in value) and kind in ("custom", "interval"):
            # "a,b" or "Name : value"
            value = next((part.split(" : ")[-1].strip() for part in query.split(",")), "")
        return "" if "$" in value or value == "auto" else value

    def _values(self, item: dict[str, Any], kind: str, name: str, known: dict[str, str]) -> dict[str, Any]:
        if kind != "query":
            return {"kind": VariableKind.TEXT}
        query = item.get("query")
        raw = text(query) or text(mapping(query).get("query"))
        source = _source(item.get("datasource"), known)
        field, selector = text(mapping(query).get("label")), text(mapping(query).get("stream"))
        if match := re.fullmatch(r"label_values\((?:(.*),)?\s*([A-Za-z_]\w*)\s*\)", raw, re.DOTALL):
            selector, field = (match[1] or "").strip(), match[2]
        if not field or not isinstance(source, DataSource):
            self._note(f"${name}: its values cannot be listed here, so it is a text field")
            return {"kind": VariableKind.TEXT}
        if text(item.get("regex")):
            self._note(f"${name}: the filter for its values is left out")
        # Ours do not depend on each other.
        selector = re.sub(r'\w+\s*(?:=~|!~|!=|=)\s*"[^"]*(?:\$|\[\[)[^"]*"\s*,?\s*', "", selector)
        selector = re.sub(r",\s*}", "}", selector)
        selector = "" if re.fullmatch(r"\{\s*\}", selector) or _REFERENCE.search(selector) else selector
        return {"kind": VariableKind.LABEL, "source": source, "field": field, "selector": selector}

    def result(self) -> list[dict[str, Any]]:
        return [item for name, item in self._result.items() if name in self._used]

    def fill(self, expression: str) -> str:
        result = ""
        for index, part in enumerate(_STRING.split(expression)):
            if index % 2 == 0:
                result += _REFERENCE.sub(self._outside, part)
                continue
            names = [match[1] or match[2] or match[3] for match in _REFERENCE.finditer(part)]
            operator = re.search(r"(=~|!~|\|=|\|~|!=|=)(\s*)$", result)
            if operator and any(name in self._names for name in names):
                if (plain := operator[1]) in _TO_REGEX:
                    result = result[: operator.start()] + _TO_REGEX[plain] + operator[2]
                    part = part[0] + self._escape(part[1:-1], part[0]) + part[-1]
                result += _REFERENCE.sub(self._inside, part)
            else:
                result += _REFERENCE.sub(self._outside, part)
        return result

    def _escape(self, content: str, quote: str) -> str:
        """The text around the variables, now that it is read as a regular expression."""
        result, position = "", 0
        for match in [*_REFERENCE.finditer(content), None]:
            plain = content[position : match.start() if match else None]
            if "\\" not in plain:
                plain = re.escape(plain)
                plain = plain if quote == "`" else plain.replace("\\", "\\\\")
            result += plain + (match[0] if match else "")
            position = match.end() if match else 0
        return result

    def _inside(self, match: re.Match[str]) -> str:
        name = match[1] or match[2] or match[3]
        if name not in self._names:
            return self._outside(match)
        self._used.add(name)
        return f"${self._names[name]}"

    def _outside(self, match: re.Match[str]) -> str:
        name = match[1] or match[2] or match[3]
        if name in _BUILT_IN:
            return _BUILT_IN[name]
        if name in self._fixed:
            if name in self._names:
                self._note(f"${name}: some queries always use {self._fixed[name]}")
            return self._fixed[name]
        if name in self._intervals:
            return "$__interval"
        self._note(f"${name} is not available here. Change the queries that use it")
        return f"${name}"


def import_dashboard(data: dict[str, Any], note: Note) -> list[DashboardIn]:
    """More than one when it has more panels than ours may have."""
    data = mapping(data.get("dashboard")) or data
    if "elements" in mapping(data.get("spec")):
        note("This is Grafana's new format (V2). Export the dashboard again as Classic or V1")
        return []
    data = mapping(data.get("spec")) or data
    title = text(data.get("title")) or "Imported"
    templates = items(mapping(data.get("templating")).get("list"))
    known = {text(item.get("name")): text(item.get("pluginId")) for item in items(data.get("__inputs"))}
    known |= {text(i.get("name")): text(i.get("query")) for i in templates if i.get("type") == "datasource"}

    def say(message: str) -> None:
        note(f"{title}: {message}")

    variables = _Variables(templates, known, say)
    panels: list[Panel] = []
    for item in _flat(data):
        name = _REFERENCE.sub(lambda m: m[1] or m[2] or m[3], text(item.get("title")))[:100] or "Panel"

        def about(message: str, name: str = name) -> None:
            say(f"{name}: {message}")

        converted = _panel(item, name, known, variables, about)
        if converted is None:
            continue
        try:
            panel = Panel.model_validate(converted)
            panel.to_domain()
        except (ValidationError, DomainError) as error:
            about(f"left out, {_reason(error)}")
            continue
        panels.append(panel)
    own = []
    for variable in variables.result():
        try:
            own.append(DashboardVariable.model_validate(variable))
        except ValidationError as error:
            say(f"${variable['name']}: left out, {_reason(error)}")
    if len(own) > MAX_VARIABLES:
        say(f"only {MAX_VARIABLES} variables are possible. Queries with the others do not work")
    pages = range(0, max(1, len(panels)), MAX_PANELS)
    if len(pages) > 1:
        say(f"split into {len(pages)} dashboards, as one may have {MAX_PANELS} panels")
    return [
        DashboardIn.model_validate(
            {
                "name": title[:64] if len(pages) == 1 else f"{title[:58]} ({page + 1})",
                "description": text(data.get("description"))[:500],
                "content": {"variables": own[:MAX_VARIABLES], "panels": panels[start : start + MAX_PANELS]},
            }
        )
        for page, start in enumerate(pages)
    ]


def _reason(error: ValidationError | DomainError) -> str:
    if isinstance(error, ValidationError):
        first = error.errors()[0]
        return f"{'.'.join(map(str, first['loc']))}: {first['msg']}"
    return str(error)


def _flat(data: dict[str, Any]) -> list[dict[str, Any]]:
    """In reading order. A closed row keeps its panels inside, old dashboards keep all of them in rows."""

    def position(item: dict[str, Any]) -> tuple[float, float]:
        grid = mapping(item.get("gridPos"))
        return number(grid.get("y")) or 0, number(grid.get("x")) or 0

    result = []
    for row in items(data.get("rows")):
        result += [{"height": row.get("height"), **panel} for panel in items(row.get("panels"))]
    for panel in sorted(items(data.get("panels")), key=position):
        result += [panel] if panel.get("type") != "row" else sorted(items(panel.get("panels")), key=position)
    return result


def _size(item: dict[str, Any]) -> dict[str, int]:
    grid = mapping(item.get("gridPos"))
    width = (number(grid.get("w")) or 0) / 2 or number(item.get("span")) or 6
    height = (number(grid.get("h")) or 0) * ROW or number(text(item.get("height")).removesuffix("px")) or 240
    return {
        "width": min((3, 4, 6, 8, 12), key=lambda size: abs(size - width)),
        "height": min((120, 240, 400), key=lambda size: abs(size - height)),
    }


def _panel(
    item: dict[str, Any], name: str, known: dict[str, str], variables: _Variables, note: Note
) -> dict[str, Any] | None:
    type_ = text(item.get("type"))
    options = mapping(item.get("options"))
    base = {"title": name, "description": text(item.get("description"))[:500], **_size(item)}
    if type_ == "text":
        content = text(options.get("content")) or text(item.get("content"))
        if options.get("mode") == "html":
            note("its HTML is shown as text")
        return {**base, "kind": PanelKind.TEXT, "text": content[:10_000]} if content else None
    kind = _KINDS.get(type_)
    if type_ in _AS_LINES:
        kind = PanelKind.LINE
        note(f"shown as lines instead of {type_}")
    if kind is None:
        note(f"left out, there is no panel like {type_ or 'this one'}")
        return None
    if any(entry.get("id") not in ("merge", "organize") for entry in items(item.get("transformations"))):
        note("its transformations are left out, so it may show more, or in another order")
    source, queries = _queries(item, known, variables, note)
    if not queries:
        note("left out, it has no query to Prometheus or Loki")
        return None
    if kind is PanelKind.LOGS:
        queries = queries[:1]
    return {**base, "kind": kind, "source": source, "queries": queries}


def _queries(
    item: dict[str, Any], known: dict[str, str], variables: _Variables, note: Note
) -> tuple[DataSource, list[dict[str, Any]]]:
    found: list[tuple[DataSource, dict[str, Any]]] = []
    for target in items(item.get("targets")):
        if target.get("hide"):
            continue
        source = _source(target.get("datasource") or item.get("datasource"), known)
        expression = text(target.get("expr"))
        if not isinstance(source, DataSource) or not expression:
            note(f"a query to {source or 'another source'} is left out")
            continue
        if not item.get("datasource") and not target.get("datasource") and looks_like_loki(expression):
            source = DataSource.LOKI
        label = text(target.get("legendFormat"))
        label = "" if label == "__auto" else _REFERENCE.sub("", label).strip()
        ref = text(target.get("refId"))
        column = _columns(item).get(f"Value #{ref}") or _columns(item).get("Value", "")
        query = {"expression": variables.fill(expression), "label": (column or label)[:200]}
        found.append((source, {**query, **_looks(item, {ref, f"Value #{ref}", column} - {""}, note)}))
    if not found:
        return DataSource.PROMETHEUS, []
    first = found[0][0]
    if any(source is not first for source, _ in found):
        note(f"only its queries to {first} are kept, as a panel has one source")
    queries = [query for source, query in found if source is first]
    if len(queries) > MAX_QUERIES:
        note(f"only its first {MAX_QUERIES} queries are kept")
    return first, queries[:MAX_QUERIES]


def _columns(item: dict[str, Any]) -> dict[str, str]:
    """New names of the columns of a table."""
    return {
        old: text(new)
        for entry in items(item.get("transformations"))
        for old, new in mapping(mapping(entry.get("options")).get("renameByName")).items()
        if text(new)
    }


def _looks(item: dict[str, Any], names: set[str], note: Note) -> dict[str, Any]:
    """Unit and limits."""
    config = mapping(item.get("fieldConfig"))
    settings = dict(mapping(config.get("defaults")))
    axes = items(item.get("yaxes"))
    settings.setdefault("unit", item.get("format") or (axes[0].get("format") if axes else None))
    for override in items(config.get("overrides")):
        if text(mapping(override.get("matcher")).get("options")) in names:
            settings |= {text(p.get("id")): p.get("value") for p in items(override.get("properties"))}
    for entry in items(settings.get("mappings")):
        if text(mapping(mapping(entry.get("options")).get("1")).get("text")).lower() == "up":
            return {"unit": Unit.STATE}
    name = text(settings.get("unit"))
    unit = _UNITS.get(name, Unit.NUMBER)
    if unit is Unit.NUMBER and name not in _PLAIN:
        note(f"the unit {name} is shown as a plain number")
    style = mapping(mapping(settings.get("custom")).get("thresholdsStyle")).get("mode", "off")
    if _KINDS.get(text(item.get("type"))) is PanelKind.LINE and style == "off":
        return {"unit": unit}
    return {"unit": unit, **_limits(mapping(settings.get("thresholds")), note)}


def _limits(thresholds: dict[str, Any], note: Note) -> dict[str, float]:
    steps = items(thresholds.get("steps"))
    if len(steps) < 2 or thresholds.get("mode") == "percentage":
        return {}
    limits = [(text(step.get("color")), number(step.get("value"))) for step in steps[1:]]
    values = [value for color, value in limits if value is not None and not re.search("green|blue", color)]
    if "red" in text(steps[0].get("color")):  # low values are the bad ones
        low = [value for _, value in limits if value is not None]
        if len(low) < 2:
            note("its limit is left out: two are needed when low values are the bad ones")
            return {}
        return {"critical_at": low[0], "warn_at": low[1]}
    if len(values) == 1:
        return {"critical_at" if "red" in limits[-1][0] else "warn_at": values[0]}
    return {"warn_at": values[0], "critical_at": values[-1]} if values else {}


def minutes(duration: Any) -> int:
    """How long a rule waits. Ours are checked every minute."""
    parts = re.findall(r"(\d+)(ms|[smhdwy])", text(duration))
    sizes = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "y": 31536000}
    return min(1440, math.ceil(sum(int(count) * sizes[unit] for count, unit in parts) / 60))


def rule_texts(rule: dict[str, Any]) -> dict[str, Any]:
    """Severity and description: the same labels and annotations in Grafana and Prometheus."""

    def simplify(match: re.Match[str]) -> str:
        if label := re.search(r"\$labels\.(\w+)", match[1]):
            return f"<{label[1]}>"
        return "<value>" if "$value" in match[1] else ""

    notes = mapping(rule.get("annotations"))
    description = text(notes.get("description")) or text(notes.get("message")) or text(notes.get("summary"))
    severity = text(mapping(rule.get("labels")).get("severity")).lower()
    is_critical = severity in ("critical", "page", "error", "high", "emergency", "disaster")
    return {
        "severity": Severity.CRITICAL if is_critical else Severity.WARNING,
        "description": re.sub(r"\{\{(.*?)\}\}", simplify, description, flags=re.DOTALL)[:500],
    }


def import_rules(found: list[dict[str, Any]], note: Note) -> list[AlertRuleIn]:
    """Rules as Grafana exports them: queries and calculations that refer to each other."""
    result = []
    for item in found:
        name = text(item.get("title"))[:100] or "Imported rule"
        content = _condition(item, lambda message, name=name: note(f"{name}: {message}"))  # type: ignore[misc]
        if isinstance(content, str):
            note(f"{name}: left out, {content}")
            continue
        content |= {"minutes": minutes(item.get("for")), **rule_texts(item)}
        try:
            result.append(
                AlertRuleIn.model_validate(
                    {"name": name, "enabled": not item.get("isPaused"), "content": content}
                )
            )
        except ValidationError as error:
            note(f"{name}: left out, {_reason(error)}")
    return result


def _condition(item: dict[str, Any], note: Note) -> dict[str, Any] | str:
    """Follow the condition back to its query. A text says why that is not possible."""
    nodes = {text(node.get("refId")): node for node in items(item.get("data"))}
    ref = text(item.get("condition"))
    limit: dict[str, Any] = {}
    for _ in range(len(nodes) + 1):
        node = nodes.get(ref)
        if node is None:
            return "its condition is not complete"
        model = mapping(node.get("model"))
        type_ = text(model.get("type"))
        conditions = items(model.get("conditions"))
        if node.get("datasourceUid") not in ("__expr__", "-100"):
            break
        if type_ in ("threshold", "classic_conditions") and len(conditions) == 1 and not limit:
            evaluator = mapping(conditions[0].get("evaluator"))
            operator, params = text(evaluator.get("type")), evaluator.get("params")
            value = number(params[0]) if isinstance(params, list) and params else None
            if operator not in ("gt", "lt", "gte", "lte") or value is None:
                return f"there is no condition like {operator or 'this one'}"
            if operator in ("gte", "lte"):
                note(f"a value of exactly {value:g} no longer counts")
            limit = {"above": operator.startswith("gt"), "threshold": value}
            refs = mapping(conditions[0].get("query")).get("params")
            ref = text(model.get("expression")) or (text(refs[0]) if isinstance(refs, list) and refs else "")
            reducer = text(mapping(conditions[0].get("reducer")).get("type"))
            if type_ == "classic_conditions" and reducer != "last":
                note(f"uses the newest value instead of {reducer}")
        elif type_ == "math" and not limit:
            match = re.fullmatch(r"\s*\$\{?(\w+)\}?\s*([<>])\s*(-?[\d.]+)\s*", text(model.get("expression")))
            value = number(match[3]) if match else None
            if match is None or value is None:
                return "its calculation cannot be translated"
            limit, ref = {"above": match[2] == ">", "threshold": value}, match[1]
        elif type_ in ("reduce", "resample"):
            if (reducer := text(model.get("reducer"))) not in ("last", ""):
                note(f"uses the newest value instead of {reducer}")
            ref = text(model.get("expression")).strip("${}")
        else:
            return "its condition cannot be translated"
    else:
        return "its condition refers to itself"
    if not limit:
        return "it has no limit"
    expression = text(model.get("expr"))
    source = _source(model.get("datasource") or node.get("datasourceUid"), {})
    if not expression or not isinstance(source, DataSource):
        return "its query is not to Prometheus or Loki"
    if not mapping(model.get("datasource")).get("type") and looks_like_loki(expression):
        source = DataSource.LOKI  # the id alone may be random
    return {"expression": _Variables([], {}, note).fill(expression), "source": source, **limit}


# --- to Grafana ---


def export_dashboard(dashboard: DashboardResultDTO) -> dict[str, Any]:
    """For Dashboards > New > Import, which asks for the data sources in __inputs."""
    content = dashboard.content
    panels, x, y, line = [], 0, 0, 0
    for index, panel in enumerate(content.panels):
        width, height = panel.width * 2, round(panel.height / ROW)
        if x + width > 24:
            x, y, line = 0, y + line, 0
        panels.append(
            {
                "id": index + 1,
                "gridPos": {"x": x, "y": y, "w": width, "h": height},
                **_export_panel(panel),
            }
        )
        x, line = x + width, max(line, height)
    sources = {item.source for item in content.panels} | {item.source for item in content.variables}
    used = [source for source in DataSource if source in sources]
    return {
        "__inputs": [
            {
                "name": f"DS_{source.upper()}",
                "label": source.capitalize(),
                "type": "datasource",
                "pluginId": source.value,
                "pluginName": source.capitalize(),
            }
            for source in used
        ],
        "title": dashboard.name,
        "description": dashboard.description,
        "schemaVersion": 39,
        "time": {"from": "now-1h", "to": "now"},
        "refresh": "1m",
        "templating": {"list": [_export_variable(variable) for variable in content.variables]},
        "panels": panels,
    }


def _datasource(source: DataSource) -> dict[str, str]:
    return {"type": source.value, "uid": f"${{DS_{source.upper()}}}"}


def _export_variable(variable: DomainVariable) -> dict[str, Any]:
    base = {"name": variable.name, "label": variable.title}
    if variable.kind is VariableKind.TEXT:
        # Empty means everything here; a text field of Grafana has to say so.
        return {**base, "type": "textbox", "query": ".*", "current": {"text": ".*", "value": ".*"}}
    selector = f"{variable.selector}, " if variable.selector else ""
    return {
        **base,
        "type": "query",
        "datasource": _datasource(variable.source),
        "query": f"label_values({selector}{variable.field})",
        "refresh": 2,
        "multi": True,
        "includeAll": True,
        "allValue": ".*",
        "current": {"text": ["All"], "value": ["$__all"]},
    }


def _export_panel(panel: DomainPanel) -> dict[str, Any]:
    base = {"title": panel.title, "description": panel.description}
    if panel.kind is PanelKind.TEXT:
        return {**base, "type": "text", "options": {"mode": "markdown", "content": panel.text}}
    is_table = panel.kind is PanelKind.TABLE
    refs = [chr(ord("A") + index) for index in range(len(panel.queries))]
    result: dict[str, Any] = {
        **base,
        "type": "timeseries" if panel.kind is PanelKind.LINE else panel.kind.value,
        "datasource": _datasource(panel.source),
        "targets": [
            {
                "refId": ref,
                "datasource": _datasource(panel.source),
                "expr": query.expression,
                "legendFormat": query.label or "__auto",
                **(
                    {"instant": True, "range": False}
                    if panel.kind in (PanelKind.STAT, PanelKind.TABLE)
                    else {}
                ),
                **({"format": "table"} if is_table else {}),
            }
            for ref, query in zip(refs, panel.queries, strict=True)
        ],
        "fieldConfig": {
            "defaults": {},
            "overrides": [
                {
                    "matcher": {"id": "byName", "options": query.label or f"Value #{ref}"}
                    if is_table and len(refs) > 1
                    else {"id": "byFrameRefID", "options": ref},
                    "properties": [
                        {"id": key, "value": value} for key, value in _export_looks(query, panel.kind).items()
                    ],
                }
                for ref, query in zip(refs, panel.queries, strict=True)
            ],
        },
    }
    if is_table:
        value = "Value #{}" if len(refs) > 1 else "Value"
        names = {value.format(r): q.label for r, q in zip(refs, panel.queries, strict=True) if q.label}
        result["transformations"] = [
            {"id": "merge", "options": {}},
            {"id": "organize", "options": {"excludeByName": {"Time": True}, "renameByName": names}},
        ]
    return result


def _export_looks(query: DomainQuery, kind: PanelKind) -> dict[str, Any]:
    looks: dict[str, Any] = {"unit": _GRAFANA_UNITS[query.unit]}
    warn, critical = query.warn_at, query.critical_at
    if query.unit is Unit.STATE:
        texts = {"0": {"text": "Down", "color": "red"}, "1": {"text": "Up", "color": "green"}}
        looks["mappings"] = [{"type": "value", "options": texts}]
    elif warn is not None or critical is not None:
        if warn is not None and critical is not None and critical < warn:
            steps = [("red", None), ("orange", critical), ("green", warn)]
        else:
            steps = [("green", None), ("orange", warn), ("red", critical)]
        looks["thresholds"] = {
            "mode": "absolute",
            "steps": [
                {"color": color, "value": value}
                for index, (color, value) in enumerate(steps)
                if index == 0 or value is not None
            ],
        }
        if kind is PanelKind.LINE:
            looks["custom.thresholdsStyle"] = {"mode": "line"}
    return looks


def export_rules(rules: list[AlertRuleDTO]) -> dict[str, Any]:
    """For /etc/grafana/provisioning/alerting. Data sources are found by the ids prometheus and loki."""
    return {
        "apiVersion": 1,
        "groups": [
            {
                "orgId": 1,
                "name": "autodeploy",
                "folder": "AutoDeploy",
                "interval": "1m",
                "rules": [_export_rule(rule) for rule in rules],
            }
        ],
    }


def _export_rule(rule: AlertRuleDTO) -> dict[str, Any]:
    content = rule.content
    evaluator = {"type": "gt" if content.above else "lt", "params": [content.threshold]}
    return {
        "uid": str(rule.id),
        "title": rule.name,
        "condition": "C",
        "data": [
            {
                "refId": "A",
                "relativeTimeRange": {"from": 3600, "to": 0},
                "datasourceUid": content.source.value,
                "model": {
                    "refId": "A",
                    "expr": content.expression,
                    "instant": True,
                    **({"queryType": "instant"} if content.source is DataSource.LOKI else {}),
                },
            },
            {
                "refId": "C",
                "datasourceUid": "__expr__",
                "model": {
                    "refId": "C",
                    "type": "threshold",
                    "expression": "A",
                    "conditions": [{"evaluator": evaluator}],
                },
            },
        ],
        "for": f"{content.minutes}m",
        "noDataState": "OK",
        "execErrState": "Error",
        "isPaused": not rule.enabled,
        "labels": {"severity": content.severity.value},
        "annotations": {"description": content.description},
    }
