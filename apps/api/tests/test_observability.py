import base64
import json
import time
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from autodeploy.deployments.core.domain.ids import DeploymentID
from autodeploy.observability.infrastructure import telemetry
from autodeploy.runtime.infrastructure.containers import container_spec
from autodeploy.shared.infrastructure.config import get_config
from autodeploy.unit_of_work import SAUnitOfWork
from tests.helpers import make_app


@pytest.fixture
def answers(monkeypatch: pytest.MonkeyPatch) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Requests made to the stack, and what it answers per URL ending."""
    requests: list[dict[str, Any]] = []
    responses: dict[str, Any] = {}

    async def get(url: str, **params: Any) -> Any:
        requests.append({"url": url, **params})
        return next(value for ending, value in responses.items() if url.endswith(ending))

    monkeypatch.setattr(telemetry, "get", get)
    monkeypatch.setattr(get_config(), "observability", True)
    return requests, responses


async def test_disabled(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/observability")).json() == {"enabled": False, "grafana_url": None}
    app = await make_app(client)
    assert (await client.get(f"/api/v1/applications/{app['id']}/telemetry/logs")).status_code == 409


async def test_log_search_cannot_leave_the_application(
    client: httpx.AsyncClient, answers: tuple[list[dict[str, Any]], dict[str, Any]]
) -> None:
    requests, responses = answers
    now = time.time_ns()
    streams = [
        {"stream": {"level": "error", "trace_id": "ab"}, "values": [[str(now), "second"]]},
        {"stream": {}, "values": [[str(now - 10**9), "first"]]},
    ]
    responses["query_range"] = {"data": {"result": streams}}
    app = await make_app(client)
    url = f"/api/v1/applications/{app['id']}/telemetry/logs"
    search = '"} or {app_id=~".+"} |= "\\'
    found = await client.get(url, params={"search": search, "level": "warning"})
    assert [line["text"] for line in found.json()] == ["first", "second"]
    query = requests[0]["query"]
    prefix = f'{{app_id="{app["id"]}"}} |= '
    assert query.startswith(prefix)
    literal, end = json.JSONDecoder().raw_decode(query.removeprefix(prefix))
    assert literal == search
    assert query.removeprefix(prefix)[end:] == ' | level=~"(?i)warn.*"'
    assert (await client.get(url, params={"level": 'x"'})).status_code == 422


async def test_metrics_merge_into_rows(
    client: httpx.AsyncClient, answers: tuple[list[dict[str, Any]], dict[str, Any]]
) -> None:
    requests, responses = answers
    responses["query_range"] = {"data": {"result": [{"values": [[1000, "0.5"], [1015, "NaN"]]}]}}
    app = await make_app(client)
    rows = (await client.get(f"/api/v1/applications/{app['id']}/telemetry/metrics")).json()
    assert [row["at"] for row in rows] == [1_000_000, 1_015_000]
    assert rows[0]["cpu"] == 0.5
    assert rows[1]["cpu"] is None
    assert len(requests) == 5


async def test_trace_spans(
    client: httpx.AsyncClient, answers: tuple[list[dict[str, Any]], dict[str, Any]]
) -> None:
    def span(number: int, start: int, **extra: Any) -> dict[str, Any]:
        key = base64.b64encode(bytes([number])).decode()
        return {"spanId": key, "name": f"s{number}", "startTimeUnixNano": str(start),
                "endTimeUnixNano": str(start + 5_000_000), **extra}  # fmt: skip

    child = span(2, 3_000_000, parentSpanId=span(1, 0)["spanId"], status={"code": "STATUS_CODE_ERROR"})
    resource = {"attributes": [{"key": "service.name", "value": {"stringValue": "shop-api"}}]}
    batch = {"resource": resource, "scopeSpans": [{"spans": [child, span(1, 1_000_000)]}]}
    answers[1]["/api/traces/abc"] = {"batches": [batch]}
    root, second = (await client.get("/api/v1/traces/abc")).json()
    assert (root["name"], root["parent_id"], root["service"]) == ("s1", None, "shop-api")
    assert (second["parent_id"], second["offset_ms"], second["duration_ms"], second["error"]) == (
        root["id"], 2, 5, True)  # fmt: skip


async def test_container_settings(client: httpx.AsyncClient) -> None:
    app = await make_app(client, metrics_port=9100)
    created = (await client.post(f"/api/v1/applications/{app['id']}/deployments")).json()

    async def spec(
        variables: dict[str, str], *, observability: bool
    ) -> tuple[dict[str, str], dict[str, str]]:
        async with SAUnitOfWork() as uow:
            deployment = await uow.deployments.get(DeploymentID(UUID(created["id"])))
        assert deployment
        result = container_spec(deployment, "x", variables, observability=observability)
        return dict(item.split("=", 1) for item in result["Env"]), result["Labels"]

    environment, labels = await spec({}, observability=False)
    assert not any(name.startswith("OTEL_") for name in environment)
    assert labels["autodeploy.metrics.port"] == "9100"
    environment, _ = await spec({"OTEL_SERVICE_NAME": "mine"}, observability=True)
    assert environment["OTEL_SERVICE_NAME"] == "mine"  # the user's variables win
    assert f"autodeploy.app_id={app['id']}" in environment["OTEL_RESOURCE_ATTRIBUTES"]
    assert (await client.get(f"/api/v1/applications/{uuid4()}/telemetry/traces")).status_code == 404


async def test_unknown_trace_is_empty(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_config(), "observability", True)
    real_get = httpx.AsyncClient.get

    async def get(self: httpx.AsyncClient, url: str, **options: Any) -> httpx.Response:
        return await real_get(self, url, **options) if self is client else httpx.Response(404)

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    response = await client.get("/api/v1/traces/abc")
    assert (response.status_code, response.json()) == (200, [])
