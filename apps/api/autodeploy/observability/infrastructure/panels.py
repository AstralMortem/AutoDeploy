"""Runs the queries of dashboard panels."""

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from autodeploy.observability.core.application.exceptions import InvalidPanelQuery
from autodeploy.observability.core.application.queries import SeriesDTO

# A regular expression, not yet a string: the characters that could end a string in PromQL or LogQL.
_QUOTES = {"'": r"\x27", "`": r"\x60"}


def fill(expression: str, values: Mapping[str, Sequence[str]], *, window: int, seconds: int) -> str:
    """Replace $name. Values come from every user, so they can only match text, never change the query.
    They belong into a regular expression: label=~"$name". Nothing chosen matches everything."""
    known = {"__rate_interval": f"{window}s", "__interval": f"{window}s", "__range": f"{seconds}s"}
    for name, chosen in values.items():
        pattern = "|".join(re.escape(value) for value in chosen if value) or ".*"
        for quote, escaped in _QUOTES.items():
            pattern = pattern.replace(quote, escaped)
        known.setdefault(name, json.dumps(pattern, ensure_ascii=False)[1:-1])

    def replace(match: re.Match[str]) -> str:
        if match[1] not in known:
            raise InvalidPanelQuery(f"There is no variable ${match[1]}")
        return known[match[1]]

    return re.sub(r"\$([A-Za-z_]\w*)", replace, expression)


def name_series(template: str, labels: Mapping[str, str]) -> str:
    if template:
        return re.sub(r"{{\s*(\w+)\s*}}", lambda match: labels.get(match[1], ""), template).strip()
    return ", ".join(value for name, value in labels.items() if name != "__name__") or labels.get(
        "__name__", "value"
    )


def number(raw: str) -> float | None:
    value = float(raw)
    return value if math.isfinite(value) else None  # JSON has no NaN


def series_of(answer: dict[str, Any]) -> list[tuple[dict[str, str], list[tuple[int, float | None]]]]:
    """Labels and points of each series, for every kind of numeric answer."""
    kind, result = answer["data"]["resultType"], answer["data"]["result"]
    if kind == "scalar":
        return [({}, [(int(result[0] * 1000), number(result[1]))])]
    if kind not in ("matrix", "vector"):
        raise InvalidPanelQuery("This query returns no numbers. Count the lines, or use a logs panel")
    return [
        (
            item["metric"],
            [
                (int(at * 1000), number(raw))
                for at, raw in (item["values"] if kind == "matrix" else [item["value"]])
            ],
        )
        for item in result
    ]


def fill_gaps(series: list[SeriesDTO], *, start: int, end: int, step: int) -> list[SeriesDTO]:
    """Give every series the same moments. Without the empty ones a chart would draw events hours apart
    side by side."""
    moments = [at for item in series for at, _ in item.points]
    if not moments:
        return series
    # Loki moves the start to a multiple of the step, so count from a moment it returned.
    first = min(moments)
    grid = range(first - max(0, first - start) // step * step, max(end, *moments) + 1, step)
    return [
        replace(item, points=[(at, known.get(at)) for at in grid])
        for item in series
        for known in [dict(item.points)]
    ]
