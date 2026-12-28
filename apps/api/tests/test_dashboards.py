import json
import re
import time
from typing import Any

import httpx
import pytest

from autodeploy.observability.core.application.exceptions import InvalidPanelQuery
from autodeploy.observability.core.application.queries import SeriesDTO
from autodeploy.observability.infrastructure import telemetry
from autodeploy.observability.infrastructure.built_in import built_in_dashboards
from autodeploy.observability.infrastructure.panels import fill, fill_gaps
from autodeploy.observability.presentation.schemas import DashboardContent
from autodeploy.shared.infrastructure.config import get_config
from tests.conftest import ADMIN

URL = "/api/v1/dashboards"
CONTENT: dict[str, Any] = {
    "variables": [{"name": "env", "title": "Environment", "field": "env", "selector": "up"}],
    "panels": [
        {"title": "Up", "kind": "table", "queries": [{"expression": 'up{env=~"$env"}'}, {"expression": "b"}]},
        {"title": "Rate", "queries": [{"expression": "rate(x[$__rate_interval])", "label": "{{service}}"}]},
        {"title": "Lines", "kind": "logs", "source": "loki", "queries": [{"expression": '{env=~"$env"}'}]},
    ],
}


@pytest.fixture
def stack(monkeypatch: pytest.MonkeyPatch) -> tuple[list[dict[str, Any]], list[Any]]:
    """Requests made to the stack, and its next answers."""
    requests: list[dict[str, Any]] = []
    answers: list[Any] = []

    async def get(url: str, **params: Any) -> Any:
        requests.append({"url": url, **params})
        return answers.pop(0)

    monkeypatch.setattr(telemetry, "get", get)
    monkeypatch.setattr(get_config(), "observability", True)
    return requests, answers


def vector(*series: tuple[dict[str, str], str]) -> dict[str, Any]:
    result = [{"metric": labels, "value": [1000, value]} for labels, value in series]
    return {"data": {"resultType": "vector", "result": result}}


@pytest.mark.parametrize("value", ['"} or up{x="', "a\\", "`'", "a.b|c", "$env", "line\nbreak"])
def test_values_stay_inside_their_string(value: str) -> None:
    filled = fill('up{env=~"$env"}', {"env": [value]}, window=60, seconds=3600)
    literal, end = json.JSONDecoder().raw_decode(filled.removeprefix("up{env=~"))
    assert filled.removeprefix("up{env=~")[end:] == "}"
    assert re.fullmatch(literal, value)
    assert not set("'`") & set(filled)


def test_fill() -> None:
    def run(expression: str, **values: list[str]) -> str:
        return fill(expression, values, window=60, seconds=3600)

    assert run('a{b=~"$b"}[$__range]', b=[]) == 'a{b=~".*"}[3600s]'
    assert run('a{b=~"$b"}', b=["x", "y"]) == 'a{b=~"x|y"}'
    assert run("[$__rate_interval]", __rate_interval=["1y"]) == "[60s]"
    with pytest.raises(InvalidPanelQuery):
        run("$missing")


def test_gaps_keep_their_place() -> None:
    sparse = [SeriesDTO("a", 0, [(130, 1.0)]), SeriesDTO("b", 0, [(150, 2.0), (160, None)])]
    a, b = fill_gaps(sparse, start=105, end=165, step=10)
    assert a.points == [(110, None), (120, None), (130, 1), (140, None), (150, None), (160, None)]
    assert [at for at, _ in b.points] == [at for at, _ in a.points]
    assert fill_gaps([], start=0, end=10, step=1) == []


def test_built_in_dashboards_follow_the_rules_of_the_api() -> None:
    dashboards = built_in_dashboards()
    assert len({item.id for item in dashboards}) == len(dashboards) == 4
    for dashboard in dashboards:
        DashboardContent.model_validate(dashboard.content.to_dict())
        values: dict[str, list[str]] = {variable.name: [] for variable in dashboard.content.variables}
        for panel in dashboard.content.panels:
            for query in panel.queries:
                fill(query.expression, values, window=60, seconds=3600)


async def test_edit(client: httpx.AsyncClient) -> None:
    built_in = (await client.get(URL)).json()
    assert [item["built_in"] for item in built_in] == [True] * 4
    created = await client.post(URL, json={"name": "Shop", "content": CONTENT})
    assert created.status_code == 201, created.text
    mine = f"{URL}/{created.json()['id']}"
    assert (await client.get(mine)).json() == created.json()
    assert (await client.post(URL, json={"name": "Shop"})).status_code == 409
    assert (await client.post(URL, json={"name": built_in[0]["name"]})).status_code == 409
    for index, kind in enumerate(("table", "line", "logs")):
        assert created.json()["content"]["panels"][index]["kind"] == kind

    panels = CONTENT["panels"][1:]
    changed = {"name": "Shop", "description": "x", "content": {"panels": panels}}
    assert (await client.put(mine, json=changed)).status_code == 204
    assert [item["title"] for item in (await client.get(mine)).json()["content"]["panels"]] == [
        "Rate",
        "Lines",
    ]
    for wrong in ({"title": "x"}, {**panels[1], "source": "prometheus"}, {**panels[0], "width": 5}):
        refused = await client.put(mine, json={**changed, "content": {"panels": [wrong]}})
        assert refused.status_code in (400, 422)

    fixed = f"{URL}/{built_in[0]['id']}"
    assert (await client.put(fixed, json=changed)).status_code == 409
    assert (await client.delete(fixed)).status_code == 409
    assert (await client.delete(mine)).status_code == 204
    assert (await client.get(mine)).status_code == 404


async def test_panel_data(client: httpx.AsyncClient, stack: tuple[list[dict[str, Any]], list[Any]]) -> None:
    requests, answers = stack
    id = (await client.post(URL, json={"name": "Shop", "content": CONTENT})).json()["id"]

    answers += [
        vector(({"service": "b", "__name__": "up"}, "1"), ({"service": "a"}, "NaN")),
        vector(({"service": "b"}, "3")),
    ]
    table = await client.get(f"{URL}/{id}/panels/0", params={"values": '{"env": ["production"]}'})
    assert table.json()["rows"] == [
        {"labels": {"service": "a"}, "values": [None, None]},
        {"labels": {"service": "b"}, "values": [1, 3]},
    ]
    assert requests[0]["query"] == 'up{env=~"production"}'
    assert requests[0]["url"].endswith("/query")

    now = int(time.time())
    metric = {"metric": {"service": "a"}, "values": [[now - 720, "0.5"], [now, "+Inf"]]}
    answers.append({"data": {"resultType": "matrix", "result": [metric] * 31}})
    chart = (await client.get(f"{URL}/{id}/panels/1", params={"hours": 24, "values": '{"env": []}'})).json()
    first = chart["series"][0]
    assert (first["label"], first["query"]) == ("a", 0)
    assert len(first["points"]) in (120, 121)  # a second may pass between the two clocks
    assert first["points"][-2:] == [[(now - 720) * 1000, 0.5], [now * 1000, None]]
    assert (len(chart["series"]), chart["truncated"]) == (30, True)
    assert (requests[-1]["query"], requests[-1]["step"]) == ("rate(x[720s])", 720)

    stream = {"stream": {"service": "a", "level": "error"}, "values": [["1000000000", "boom"]]}
    answers.append({"data": {"resultType": "streams", "result": [stream]}})
    logs = (await client.get(f"{URL}/{id}/panels/2", params={"values": '{"env": []}'})).json()
    assert [(line["service"], line["text"]) for line in logs["lines"]] == [("a", "boom")]

    answers.append({"data": ["staging", "production"]})
    assert (await client.get(f"{URL}/{id}/variables/env")).json() == ["production", "staging"]
    assert requests[-1]["match[]"] == "up"
    assert (await client.get(f"{URL}/{id}/panels/3")).status_code == 404
    assert (await client.get(f"{URL}/{id}/variables/other")).status_code == 404
    assert (await client.get(f"{URL}/{id}/panels/1", params={"values": '{"env": 1}'})).status_code == 422


async def test_only_administrators_write_queries(
    client: httpx.AsyncClient, stack: tuple[list[dict[str, Any]], list[Any]]
) -> None:
    preview = {"panel": json.dumps({"title": "x", "kind": "stat", "queries": [{"expression": "up"}]})}
    variable = {"variable": json.dumps({"name": "x", "title": "x", "field": "__name__"})}
    _, answers = stack
    answers += [vector(({"job": "a"}, "1")), {"data": ["up"]}]
    assert (await client.get(f"{URL}/preview/panel", params=preview)).json()["series"][0]["label"] == "a"
    assert (await client.get(f"{URL}/preview/values", params=variable)).json() == ["up"]
    invalid = {"panel": json.dumps({"title": "x"})}
    assert (await client.get(f"{URL}/preview/panel", params=invalid)).status_code == 400

    member = {"email": "member@example.com", "password": ADMIN["password"]}
    assert (await client.post("/api/v1/users", json={**member, "role": "member"})).status_code == 201
    listed = (await client.get(URL)).json()
    client.cookies.clear()
    assert (await client.get(URL)).status_code == 401
    assert (await client.post("/api/v1/auth/login", json=member)).status_code == 200
    assert (await client.get(URL)).json() == []  # the built-in ones show every project
    assert (await client.get(f"{URL}/preview/panel", params=preview)).status_code == 403
    assert (await client.get(f"{URL}/preview/values", params=variable)).status_code == 403
    assert (await client.post(URL, json={"name": "Shop"})).status_code == 403
    assert (await client.put(f"{URL}/{listed[0]['id']}", json={"name": "Shop"})).status_code == 404
    assert (await client.delete(f"{URL}/{listed[0]['id']}")).status_code == 404
    assert (await client.get(f"{URL}/{listed[3]['id']}/panels/0")).status_code == 404
