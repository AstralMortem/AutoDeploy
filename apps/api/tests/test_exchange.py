"""Import from and export to other platforms."""

import json
from typing import Any

import httpx
import pytest
import yaml

from autodeploy.github.presentation.blueprint import Blueprint, RepositoryRef
from autodeploy.github.presentation.compose import import_compose
from autodeploy.observability.core.application.exceptions import InvalidImport
from autodeploy.observability.core.application.queries import DashboardResultDTO
from autodeploy.observability.infrastructure.built_in import built_in_dashboards
from autodeploy.observability.infrastructure.panels import fill
from autodeploy.observability.presentation.exchange import MonitoringImport, export_dashboard, read
from autodeploy.resources.presentation.providers import get_providers
from tests.conftest import ADMIN
from tests.helpers import make_app
from tests.test_resources import installed

REF = RepositoryRef(installation_id=1, repository="owner/name", branch="main")


def grafana(*targets: dict[str, Any], variables: list[dict[str, Any]] | None = None, **panel: Any) -> str:
    panel = {"type": "timeseries", "title": "P", "targets": list(targets), **panel}
    return json.dumps({"title": "D", "templating": {"list": variables or []}, "panels": [panel]})


def variable(name: str, **values: Any) -> dict[str, Any]:
    return {"name": name, "type": "query", "query": f"label_values(up, {name.lower()})", **values}


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        # Ours match several values, which "=" cannot.
        ('up{env="$Env"}', 'up{env=~"$env"}'),
        ('up{env!="${Env:regex}", a="b.c"}', 'up{env!~"$env", a="b.c"}'),
        ('up{env=~"[[Env]]|x.*"}', 'up{env=~"$env|x.*"}'),
        ('up{host="a.b-$Env"}', r'up{host=~"a\\.b\\-$env"}'),
        ('{app="x"} |= "$Env"', '{app="x"} |~ "$env"'),
        ("rate(x[${__rate_interval}])", "rate(x[$__rate_interval])"),
        ("rate(x[$step])", "rate(x[5m])"),
        ("rate(x[$auto])", "rate(x[$__interval])"),
        ("topk($count, sum by ($group) (x))", "topk(7, sum by (job) (x))"),
        ('x{a="$fixed"}', 'x{a="prod"}'),
        ('label_replace(x, "a", "$1", "b", "(.*)")', 'label_replace(x, "a", "$1", "b", "(.*)")'),
    ],
)
def test_grafana_queries(expression: str, expected: str) -> None:
    variables = [
        variable("Env"),
        {"name": "step", "type": "interval", "query": "5m,1h"},
        {"name": "auto", "type": "interval", "current": {"value": "$__auto_interval_auto"}},
        {"name": "count", "type": "custom", "query": "3,7", "current": {"value": "7"}},
        variable("group", current={"value": ["job"]}),
        {"name": "fixed", "type": "constant", "query": "prod"},
    ]
    result = MonitoringImport.read(grafana({"expr": expression}, variables=variables))
    content = result.dashboards[0].content
    converted = content.panels[0].queries[0].expression
    assert converted == expected
    # Whatever is still in the query is a variable that the dashboard has.
    fill(converted, {item.name: [] for item in content.variables}, window=60, seconds=3600)


def test_grafana_panels() -> None:
    limits = {"steps": [{"color": "green", "value": None}, {"color": "red", "value": 80}]}
    low = {"steps": [{"color": "red"}, {"color": "orange", "value": 10}, {"color": "green", "value": 20}]}
    panels = [
        {
            "type": "row",
            "collapsed": True,
            "gridPos": {"y": 9},
            "panels": [{"type": "stat", "title": "Last", "targets": [{"expr": "up"}]}],
        },
        {
            "type": "gauge",
            "title": "First",
            "gridPos": {"y": 0, "x": 12, "w": 12, "h": 4},
            "targets": [
                {"expr": "a", "refId": "A"},
                {"expr": "b", "refId": "B"},
                {"expr": "c", "hide": True},
            ],
            "fieldConfig": {
                "defaults": {"unit": "percentunit", "thresholds": limits},
                "overrides": [
                    {
                        "matcher": {"id": "byFrameRefID", "options": "B"},
                        "properties": [{"id": "unit", "value": "ms"}, {"id": "thresholds", "value": low}],
                    }
                ],
            },
        },
        {"type": "geomap", "title": "Map", "targets": [{"expr": "up"}]},
        {"type": "timeseries", "title": "SQL", "datasource": {"type": "mysql", "uid": "x"}, "targets": [{}]},
        {"type": "logs", "title": "Logs", "datasource": "${DS_LOGS}", "targets": [{"expr": '{a="b"}'}]},
    ]
    inputs = [{"name": "DS_LOGS", "pluginId": "loki"}]
    data = {"dashboard": {"title": "T", "__inputs": inputs, "panels": panels}, "meta": {}}
    result = MonitoringImport.read(json.dumps(data))
    found = {panel.title: panel for panel in result.dashboards[0].content.panels}
    assert sorted(found) == ["First", "Last", "Logs"]
    first, second = found["First"].queries
    assert (found["First"].width, found["First"].height) == (6, 120)
    assert (first.unit, first.warn_at, first.critical_at) == ("ratio", None, 80)
    assert (second.unit, second.warn_at, second.critical_at) == ("number", 20, 10)
    assert found["Logs"].source == "loki"
    notes = "\n".join(result.notes)
    assert "geomap" in notes and "mysql" in notes and "unit ms" in notes


def test_large_grafana_dashboard_is_split() -> None:
    panels = [{"type": "stat", "title": str(i), "targets": [{"expr": "up"}]} for i in range(120)]
    result = MonitoringImport.read(json.dumps({"title": "Big" * 30, "panels": panels}))
    assert [len(item.content.panels) for item in result.dashboards] == [50, 50, 20]
    assert len({item.name for item in result.dashboards}) == 3


@pytest.mark.parametrize("dashboard", built_in_dashboards(), ids=lambda item: item.name)
@pytest.mark.parametrize("format", ["grafana", "autodeploy"])
def test_dashboards_survive_a_round_trip(dashboard: Any, format: Any) -> None:
    """Everything the built-in dashboards use has an equivalent in both directions."""
    original = DashboardResultDTO.from_entity(dashboard)
    result = MonitoringImport.read(export_dashboard(original, format))
    assert result.notes == []
    imported = result.dashboards[0]
    assert (imported.name, imported.description) == (dashboard.name, dashboard.description)
    ours, theirs = original.content.to_dict(), imported.content.to_domain().to_dict()
    assert theirs["panels"] == ours["panels"]
    names = {item["name"] for item in theirs["variables"]}
    assert theirs["variables"] == tuple(item for item in ours["variables"] if item["name"] in names)


def grafana_rule(expression: str, *nodes: dict[str, Any], **other: Any) -> dict[str, Any]:
    query = {"refId": "A", "datasourceUid": "abc", "model": {"expr": expression}}
    data = [query, *({"refId": node["refId"], "datasourceUid": "__expr__", "model": node} for node in nodes)]
    return {"title": "R", "condition": "C", "data": data, "for": "90s", **other}


def test_grafana_rules() -> None:
    def threshold(kind: str, value: float, ref: str = "A") -> dict[str, Any]:
        conditions = [{"evaluator": {"type": kind, "params": [value]}}]
        return {"refId": "C", "type": "threshold", "expression": ref, "conditions": conditions}

    rules = [
        grafana_rule(
            "up",
            {"refId": "B", "type": "reduce", "expression": "A", "reducer": "mean"},
            threshold("lt", 1, "B"),
            labels={"severity": "critical"},
            annotations={"description": "{{ $labels.job }} is at {{ $values.A.Value }}"},
        ),
        grafana_rule("b", {"refId": "C", "type": "math", "expression": "$A > 5"}, isPaused=True),
        grafana_rule('count_over_time({app="x"}[5m])', threshold("gt", 0)),
        grafana_rule("c", threshold("within_range", 0)),
        grafana_rule("d", threshold("gt", 0, "C")),
    ]
    result = MonitoringImport.read(yaml.safe_dump({"apiVersion": 1, "groups": [{"rules": rules}]}))
    first, second, third = result.rules
    assert first.content.model_dump(mode="json") == {
        "expression": "up",
        "threshold": 1,
        "source": "prometheus",
        "above": False,
        "minutes": 2,
        "severity": "critical",
        "unit": "number",
        "description": "<job> is at <value>",
    }
    assert (second.enabled, second.content.above, second.content.threshold) == (False, True, 5)
    assert third.content.source == "loki"
    assert any("mean" in note for note in result.notes)
    assert sum("left out" in note for note in result.notes) == 2


@pytest.mark.parametrize(
    ("expression", "query", "threshold", "above"),
    [
        ("rate(x[5m]) > 0.5", "rate(x[5m])", 0.5, True),
        ('up{a="x > 3"} < 1', 'up{a="x > 3"}', 1, False),
        ("(a > 0) / b > 1e3", "(a > 0) / b", 1000, True),
        ("up == 0", "count without () (up == 0)", 0, True),
        ("a > 5 and b > 3", "count without () (a > 5 and b > 3)", 0, True),
        ("a > b", "count without () (a > b)", 0, True),
    ],
)
def test_prometheus_rules(expression: str, query: str, threshold: float, above: bool) -> None:
    rules = [{"alert": "R", "expr": expression, "for": "1h"}, {"record": "x", "expr": "y"}]
    result = MonitoringImport.read(yaml.safe_dump({"groups": [{"name": "g", "rules": rules}]}))
    (rule,) = result.rules
    content = rule.content
    assert (content.expression, content.threshold, content.above) == (query, threshold, above)
    assert content.minutes == 60


@pytest.mark.parametrize("content", ["{", "a: [", "[]", "1", "null", "x: 1", '{"panels": 5, "title": []}'])
def test_other_files_are_refused_or_empty(content: str) -> None:
    try:
        result = MonitoringImport.read(content)
    except InvalidImport:
        return
    assert [item.content.panels for item in result.dashboards] == [[]]


async def test_rules_and_dashboards_through_the_api(client: httpx.AsyncClient) -> None:
    exported = {}
    for format in ("grafana", "prometheus", "autodeploy"):
        content = {"expression": "up", "threshold": 1, "above": False, "minutes": 3, "description": "d"}
        await client.post("/api/v1/alerts/rules", json={"name": "Down", "content": content})
        response = await client.get("/api/v1/alerts/rules/export", params={"format": format})
        assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
        exported[format] = response.text
        found = (await client.post("/api/v1/monitoring/convert", json={"content": response.text})).json()
        (rule,) = (item for item in found["rules"] if item["name"] == "Down")
        assert rule["content"]["threshold"] == 1 and rule["content"]["above"] is False
        assert rule["content"]["minutes"] == 3 and rule["content"]["description"] == "d"
    dashboard = (await client.get("/api/v1/dashboards")).json()[0]
    url = f"/api/v1/dashboards/{dashboard['id']}/export"
    file = await client.get(url, params={"format": "grafana"})
    assert file.json()["title"] == dashboard["name"]
    # Converting saves nothing, and what it returns is what the other endpoint takes.
    converted = (await client.post("/api/v1/monitoring/convert", json={"content": file.text})).json()
    mine = {**converted["dashboards"][0], "name": "Mine"}
    assert (await client.post("/api/v1/dashboards", json=mine)).status_code == 201


COMPOSE = """
x-common: &common
  restart: always
services:
  traefik: {image: "traefik:v3"}
  db:
    image: postgis/postgis:16-3.4
    environment: {POSTGRES_PASSWORD: hunter2}
  cache: {image: "docker.io/library/redis:7"}
  Web_App:
    <<: *common
    build: {context: ./api, dockerfile: docker/Dockerfile, args: [VERSION=1]}
    command: ["gunicorn", "app:app", "--bind", "0.0.0.0:8000"]
    ports: ["127.0.0.1:${PORT:-8080}:8000", "9000:9000"]
    environment:
      - DATABASE_URL=postgresql+asyncpg://app:hunter2@db:5432/app
      - CELERY_BROKER_URL=redis://cache:6379/1
      - LOG_LEVEL=${LOG_LEVEL:-info}
      - DEBUG=false
      - STRIPE_API_KEY=hunter2
      - SENTRY=https://user:hunter2@sentry.example.com/1
      - SESSION=${SESSION}
      - PRICE=5$$
    healthcheck: {test: ["CMD", "curl", "-f", "http://localhost:8000/health"]}
    deploy: {resources: {limits: {memory: 1.5G, cpus: "0.5"}}}
    labels: ["traefik.http.routers.web.rule=Host(`shop.example.com`) || Host(`www.shop.example.com`)"]
    volumes: ["uploads:/app/uploads", "./config:/config:ro", "/var/run/docker.sock:/var/run/docker.sock"]
  worker:
    image: ghcr.io/shop/worker:1
    environment: {DB_HOST: db, WORKERS: 4, EAGER: true}
    depends_on: {db: {condition: service_healthy}}
    privileged: true
"""


def test_compose_to_blueprint() -> None:
    result = import_compose(COMPOSE, get_providers())
    assert "hunter2" not in result.yaml + "".join(result.notes)
    data = yaml.safe_load(result.yaml)
    assert data["services"] == {"db": "postgres", "cache": "redis"}
    assert data["applications"]["worker"] == {
        "image": "ghcr.io/shop/worker:1",
        "services": ["db"],
        "variables": {"WORKERS": "4", "EAGER": "true"},
    }
    web = data["applications"]["web-app"]
    assert web == {
        "build_context": "api",
        "dockerfile_path": "docker/Dockerfile",
        "port": 8000,
        "health_path": "/health",
        "start_command": "gunicorn app:app --bind 0.0.0.0:8000",
        "memory_mb": 1536,
        "cpus": 0.5,
        "volumes": [{"name": "uploads", "path": "/app/uploads"}],
        "strategy": "recreate",
        "services": [
            {"name": "db", "scheme": "postgresql+asyncpg"},
            {"name": "cache", "variable": "CELERY_BROKER_URL"},
        ],
        "variables": {"LOG_LEVEL": "info", "DEBUG": "false", "PRICE": "5$"},
        "secrets": ["STRIPE_API_KEY", "SENTRY", "SESSION"],
        "domains": ["shop.example.com", "www.shop.example.com"],
    }
    notes = "\n".join(result.notes)
    for expected in ("9000", "VERSION", "Docker", "./config", "privileged", "DB_HOST", "traefik", "web-app"):
        assert expected in notes
    assert "Correct this" not in notes
    Blueprint.parse(result.yaml.encode(), REF)


async def test_bad_compose_files(client: httpx.AsyncClient) -> None:
    for content in ("services: {db: {image: postgres}}", "a: 1", "services: [1]", "{"):
        response = await client.post("/api/v1/github/convert/compose", json={"content": content})
        assert response.status_code == 400, response.text


async def test_environment_export(client: httpx.AsyncClient) -> None:
    await installed()
    job = {"name": "clean", "command": "true", "schedule": "0 3 * * *"}
    volumes = [{"name": "data", "path": "/d"}]
    app = await make_app(client, memory_mb=256, volumes=volumes, strategy="recreate", jobs=[job])
    environment, project = app["environment"]["id"], app["environment"]["project"]["name"]
    prefix = project.replace(" ", "-")
    body = {"name": "db", "kind": "postgres"}
    db = (await client.post(f"/api/v1/environments/{environment}/resources", json=body)).json()
    link = {"resource_id": db["id"], "variable": "DB", "scheme": "postgres"}
    created = await client.post(f"/api/v1/applications/{app['id']}/links", json=link)
    assert created.status_code == 201, created.text
    variables = [
        {"name": "PRICE", "value": "5$", "is_secret": False, "is_build": True},
        {"name": "KEY", "value": "hunter2"},
    ]
    await client.put(f"/api/v1/applications/{app['id']}/variables", json=variables)
    domain = {"hostname": "www.example.com", "https": True}
    await client.post(f"/api/v1/applications/{app['id']}/domains", json=domain)
    rule = {"expression": f'up{{service="{prefix}-web", other="my-{prefix}-web"}}', "threshold": 1}
    for name in (f"{project}: Down", "Someone else's"):
        await client.post("/api/v1/alerts/rules", json={"name": name, "content": rule})

    url = f"/api/v1/github/environments/{environment}/export"
    exported = (await client.get(url)).text
    assert "hunter2" not in exported and "PRICE" in exported.split("services:")[0]
    data = yaml.safe_load(exported)
    assert data["services"] == {"db": "postgres"}
    assert data["applications"]["web"] == {
        "image": "nginx:alpine",
        "port": 80,
        "memory_mb": 256,
        "volumes": [{"name": "data", "path": "/d"}],
        "strategy": "recreate",
        "jobs": [job],
        "services": [{"name": "db", "variable": "DB", "scheme": "postgres"}],
        "variables": {"PRICE": "5$"},
        "secrets": ["KEY"],
        "domains": ["www.example.com"],
    }
    assert list(data["alerts"]) == ["Down"]
    assert data["alerts"]["Down"]["expression"] == f'up{{service="$project-web", other="my-{prefix}-web"}}'
    assert Blueprint.parse(exported.encode(), REF).missing_secrets() == ["KEY"]

    compose = (await client.get(url, params={"format": "compose"})).text
    web = yaml.safe_load(compose)["services"]["web"]
    assert "hunter2" not in compose
    assert web["environment"] == {
        "PRICE": "5$$",
        "KEY": "${KEY:?}",
        "DB": "postgres://app:${DB_PASSWORD:?}@db:5432/app",
    }
    back = yaml.safe_load(import_compose(compose, get_providers()).yaml)["applications"]["web"]
    assert back["services"] == data["applications"]["web"]["services"]
    assert back["volumes"] == [{"name": "web-data", "path": "/d"}]


async def test_members_can_convert_but_not_save(client: httpx.AsyncClient) -> None:
    member = {**ADMIN, "email": "m@example.com", "role": "member"}
    await client.post("/api/v1/users", json=member)
    await client.post("/api/v1/auth/login", json=member)
    file = {"content": grafana({"expr": "up"})}
    converted = await client.post("/api/v1/monitoring/convert", json=file)
    assert converted.status_code == 200
    assert (
        await client.post("/api/v1/dashboards", json=converted.json()["dashboards"][0])
    ).status_code == 403


@pytest.mark.parametrize("url", ["/api/v1/monitoring/convert", "/api/v1/github/convert/compose"])
async def test_aliases_cannot_fill_the_memory(client: httpx.AsyncClient, url: str) -> None:
    lines = ["dashboards: 1", "services: {}", "a0: &a0 [x, x, x, x, x, x, x, x, x]"]
    lines += [f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 9)}]" for i in range(1, 10)]
    response = await client.post(url, json={"content": "\n".join(lines)})
    assert response.status_code == 400 and "aliases" in response.text, response.text
    with pytest.raises(InvalidImport):
        read("a: &a [*a]")
    assert read("a: &a {b: c}\nd: *a") == {"a": {"b": "c"}, "d": {"b": "c"}}
