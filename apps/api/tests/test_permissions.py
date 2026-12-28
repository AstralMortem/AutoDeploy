"""What members see of projects, as a non-member, a viewer and an editor."""

import re
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.routing import iter_route_contexts
from starlette.routing import Route

from autodeploy.access import check_routes
from autodeploy.deployments.infrastructure.orm import JobRunORM
from autodeploy.identity.core.domain.access import Access, Level
from autodeploy.networking.infrastructure.orm import DomainORM
from autodeploy.observability.core.application.queries import SpanDTO
from autodeploy.observability.infrastructure.orm import DashboardORM, IssueORM
from autodeploy.observability.infrastructure.telemetry import StackTelemetry
from autodeploy.operations.infrastructure.orm import EventORM
from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.db.session import session_scope
from tests.conftest import ADMIN, build_app
from tests.helpers import make_app
from tests.test_resources import create, installed

EMPTY: dict[str, Any] = {"variables": [], "panels": []}
MEMBER = {"email": "m@example.com", "password": "another long one", "role": "member"}


async def _fill(client: httpx.AsyncClient) -> tuple[dict[str, Any], dict[str, str]]:
    """An application with one of everything, and the ids by their name in paths."""
    await installed()
    app = await make_app(client)
    resource = await create(client, app, "redis")
    link = await client.post(f"/api/v1/applications/{app['id']}/links", json={"resource_id": resource})
    deployment = await client.post(f"/api/v1/applications/{app['id']}/deployments", json={})
    project = app["environment"]["project"]
    id = UUID(app["id"])
    async with session_scope() as session:
        rows = {
            "run_id": JobRunORM(application_id=id, name="a", command="a", timeout_minutes=1, status="failed"),
            "domain_id": DomainORM(application_id=id, hostname=f"{uuid4().hex}.example.com"),
            "issue_id": IssueORM(
                application_id=id,
                fingerprint=uuid4().hex,
                title="Broken",
                culprit="",
                level="error",
                status="open",
                count=1,
                last_seen=clock.now(),
                announced=True,
            ),
            "dashboard_id": DashboardORM(name=f"{project['name']}: Overview", description="", content=EMPTY),
        }
        session.add_all(rows.values())
        for link_to in (f"/applications/{id}", f"/deployments/{deployment.json()['id']}"):
            session.add(EventORM(level="error", title=project["name"], message="", link=link_to))
        await session.flush()
        ids = {name: str(row.id) for name, row in rows.items()}
    ids |= {
        "deployment_id": deployment.json()["id"],
        "project_id": project["id"],
        "environment_id": app["environment"]["id"],
        "application_id": app["id"],
        "resource_id": resource,
        "link_id": link.json()["id"],
    }
    return app, ids


def _calls(ids: dict[str, str]) -> list[tuple[str, str, str]]:
    result = []
    for route in iter_route_contexts(build_app().routes):
        template = route.path or ""
        if set(re.findall(r"\{(\w+)", template)) & ids.keys():
            path = re.sub(r"\{(\w+)(:\w+)?\}", lambda match: ids.get(match[1], "1"), template)
            result += [(method, path, template) for method in route.methods or ()]
    return result


async def _as(client: httpx.AsyncClient, user: dict[str, str]) -> None:
    response = await client.post("/api/v1/auth/login", json=user)
    assert response.status_code == 200, response.text


async def test_every_endpoint_checks_the_project(client: httpx.AsyncClient) -> None:
    _, ids = await _fill(client)
    user = (await client.post("/api/v1/users", json=MEMBER)).json()["id"]
    calls = _calls(ids)
    assert len(calls) > 45

    await _as(client, MEMBER)
    for method, path, route in calls:
        response = await client.request(method, path, json={})
        assert response.status_code in (403, 404), (method, route, response.text)
        # 403 only for what no member may do anywhere.
        if response.status_code == 403:
            assert "Administrators only" in response.text, (method, route, response.text)

    await _as(client, ADMIN)
    members = f"/api/v1/projects/{ids['project_id']}/members"
    assert (await client.put(f"{members}/{user}", json={"level": "viewer"})).status_code == 204
    assert (await client.get(members)).json() == [
        {"user_id": user, "email": MEMBER["email"], "level": "viewer"}
    ]
    await _as(client, MEMBER)
    for method, path, route in calls:
        if method != "GET":
            response = await client.request(method, path, json={})
            assert response.status_code == 403, (method, route, response.text)
    project = f"/api/v1/projects/{ids['project_id']}"
    assert (await client.get(project)).json()["can_edit"] is False
    assert len((await client.get("/api/v1/events")).json()) == 2
    for path in ("deployments", "resources", "errors", "dashboards", "projects"):
        assert len((await client.get(f"/api/v1/{path}")).json()) == 1, path

    await _as(client, ADMIN)
    await client.put(f"{members}/{user}", json={"level": "editor"})
    await _as(client, MEMBER)
    assert (await client.get(project)).json()["can_edit"] is True
    url = f"/api/v1/applications/{ids['application_id']}"
    assert (await client.patch(url, json={"memory_mb": 128})).status_code == 200
    assert (await client.delete(project)).status_code == 403
    assert (await client.post("/api/v1/projects", json={"name": "mine"})).status_code == 403

    await _as(client, ADMIN)
    assert (await client.delete(f"{members}/{user}")).status_code == 204
    assert (await client.put(f"{members}/{uuid4()}", json={"level": "viewer"})).status_code == 404
    await _as(client, MEMBER)
    assert (await client.get(project)).status_code == 404


async def test_lists_show_only_own_projects(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, ids = await _fill(client)
    other, _ = await _fill(client)
    async with session_scope() as session:
        session.add(EventORM(level="error", title="Disk is full", message="", link="/infrastructure"))
        session.add(DashboardORM(name="Everything", description="", content=EMPTY))
    content = {"expression": "up", "threshold": 1, "minutes": 5, "unit": "percent"}
    rule = {"name": f"{other['environment']['project']['name']}: x", "content": content}
    assert (await client.post("/api/v1/alerts/rules", json=rule)).status_code == 204
    user = (await client.post("/api/v1/users", json=MEMBER)).json()["id"]
    await client.put(f"/api/v1/projects/{ids['project_id']}/members/{user}", json={"level": "editor"})

    names = [item["environment"]["project"]["name"].replace(" ", "-") + "-web" for item in (app, other)]
    spans = [SpanDTO(name, None, "GET", name, 0, 1, False) for name in names]

    async def trace(self: StackTelemetry, trace_id: str) -> list[SpanDTO]:
        return spans

    monkeypatch.setattr(StackTelemetry, "trace", trace)
    assert len((await client.get("/api/v1/traces/abc")).json()) == 2

    await _as(client, MEMBER)
    events = (await client.get("/api/v1/events")).json()
    assert {item["title"] for item in events} == {app["environment"]["project"]["name"]}
    for path in ("deployments", "resources", "errors", "projects", "dashboards", "traces/abc"):
        found = (await client.get(f"/api/v1/{path}")).json()
        assert len(found) == 1, (path, found)
    hidden = {"application_id": other["id"]}
    for path in ("deployments", "errors"):
        assert (await client.get(f"/api/v1/{path}", params=hidden)).json() == []
    assert (await client.get("/api/v1/alerts/rules")).json()["rules"] == []
    assert "up" not in (await client.get("/api/v1/alerts/rules/export")).text


async def test_catalog_needs_an_own_environment(client: httpx.AsyncClient) -> None:
    _, ids = await _fill(client)
    user = (await client.post("/api/v1/users", json=MEMBER)).json()["id"]
    await _as(client, MEMBER)
    into = f"/api/v1/catalog/grafana/environments/{ids['environment_id']}"
    assert (await client.post("/api/v1/catalog/grafana", json={"name": "g"})).status_code == 403
    assert (await client.post(into, json={"name": "g"})).status_code == 404
    await _as(client, ADMIN)
    await client.put(f"/api/v1/projects/{ids['project_id']}/members/{user}", json={"level": "editor"})
    await _as(client, MEMBER)
    assert (await client.post(into, json={"name": "g"})).status_code == 202


def test_dashboards_belong_to_the_longest_name() -> None:
    short, long = uuid4(), uuid4()
    access = Access({short: Level.VIEWER}, {"shop": short, "shop: eu": long})
    assert access.sees_named("shop: Overview")
    assert not access.sees_named("shop: eu: Overview")
    assert not access.sees_named("Overview")


def test_unknown_ids_stop_the_start() -> None:
    with pytest.raises(RuntimeError, match="thing_id"):
        check_routes([Route("/things/{thing_id}", lambda request: None)])


async def test_export_leaves_out_a_project_with_a_longer_name(client: httpx.AsyncClient) -> None:
    ids = [
        (await client.post("/api/v1/projects", json={"name": name})).json()["environments"][0]["id"]
        for name in ("shop", "shop: eu")
    ]
    rule = {"content": {"expression": "up", "threshold": 1, "minutes": 5, "unit": "percent"}}
    for name in ("shop: Ours", "shop: eu: Theirs"):
        assert (await client.post("/api/v1/alerts/rules", json={"name": name, **rule})).status_code == 204
        assert (await client.post("/api/v1/dashboards", json={"name": name})).status_code < 300
    found = [(await client.get(f"/api/v1/github/environments/{id}/export")).text for id in ids]
    assert "Ours" in found[0] and "Theirs" not in found[0]
    assert "Theirs" in found[1] and "Ours" not in found[1]
