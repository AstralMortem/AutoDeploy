import json
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest

import autodeploy.models  # noqa: F401
from autodeploy.observability.core.application.exceptions import InvalidPanelQuery, StackFailed
from autodeploy.observability.core.domain.alerts import RuleContent, RuleState, format_value
from autodeploy.observability.core.domain.enums import Unit
from autodeploy.observability.infrastructure import telemetry
from autodeploy.observability.presentation import jobs as observability
from autodeploy.observability.presentation.schemas import AlertRuleIn
from autodeploy.operations.presentation import jobs as operations
from autodeploy.shared.core.domain import clock
from autodeploy.shared.infrastructure.config import get_config
from tests.conftest import ADMIN
from tests.helpers import drain
from tests.test_errors import envelope, failure, make_sdk

RULES = "/api/v1/alerts/rules"
SETTINGS = "/api/v1/settings/alerting"
TOKEN = "123:secret-Token_1"


class World:
    """The clock, the answers of the observability stack, and what was sent to whom."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, client: httpx.AsyncClient) -> None:
        self.client = client
        self.now = clock.now() + timedelta(minutes=1)  # jobs keep the real time, and must be due
        self.values: dict[str, float] | Exception = {}
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.answer = httpx.Response(200)
        monkeypatch.setattr(clock, "now", lambda: self.now)
        monkeypatch.setattr(telemetry, "get", self._get)
        monkeypatch.setattr(get_config(), "observability", True)
        real = httpx.AsyncClient.post

        async def post(http: httpx.AsyncClient, url: str, **options: Any) -> httpx.Response:
            if http is client:
                return await real(http, url, **options)
            self.sent.append((url, options["json"]))
            return self.answer

        monkeypatch.setattr(httpx.AsyncClient, "post", post)

    async def _get(self, url: str, **params: Any) -> Any:
        if isinstance(self.values, Exception):
            raise self.values
        result = [{"metric": {"service": k}, "value": [1, str(v)]} for k, v in self.values.items()]
        return {"data": {"resultType": "vector", "result": result}}

    async def after(self, minutes: float, values: dict[str, float] | Exception | None = None) -> list[str]:
        """Titles sent by what the worker does then."""
        self.now += timedelta(minutes=minutes)
        if values is not None:
            self.values = values
        await observability.check_alert_rules()
        await operations.check_alerts()
        return await self.titles()

    async def titles(self) -> list[str]:
        await drain()
        sent, self.sent = self.sent, []
        return sorted(body["text"].split("\n")[0].removeprefix("[AutoDeploy] ") for _, body in sent)

    async def rules(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = (await self.client.get(RULES)).json()["rules"]
        return found

    async def add_channel(self, **changes: Any) -> None:
        body = {"name": "Chat", "kind": "webhook", "webhook_url": "https://hooks.example.com/x", **changes}
        response = await self.client.post(f"{SETTINGS}/channels", json=body)
        assert response.status_code == 204, response.text

    async def policy(self, **changes: Any) -> None:
        response = await self.client.put(SETTINGS, json=changes)
        assert response.status_code == 204, response.text


@pytest.fixture
def world(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(monkeypatch, client)


def rule(**content: Any) -> dict[str, Any]:
    content = {"expression": "x", "threshold": 5, "minutes": 5, "unit": "percent", **content}
    return {"name": "Many failures", "content": content}


async def test_rule_fires_after_its_time_and_resolves(client: httpx.AsyncClient, world: World) -> None:
    await world.add_channel()
    assert (await client.post(RULES, json=rule(description="Look."))).status_code == 204
    assert (await client.post(RULES, json=rule())).status_code == 409
    assert (await world.rules())[0]["status"] == "unknown"

    assert await world.after(0, {"api": 7, "web": 5}) == []
    assert (await world.rules())[0]["status"] == "pending"
    assert await world.after(4) == []
    assert await world.after(1, {"api": 9.5, "web": 6}) == ["⚠️ Many failures: api"]
    assert await world.after(1) == []
    (found,) = await world.rules()
    assert (found["status"], [b["label"] for b in found["breaches"]]) == ("firing", ["api", "web"])
    (event,) = (await client.get("/api/v1/events?open_only=true")).json()
    assert (event["message"], event["level"]) == ("9.5%, above 5% for 5 min. Look.", "warning")

    # Nothing is known during an outage, so nothing changes. After a while that is an alert itself.
    assert await world.after(1, StackFailed("no answer")) == []
    assert await world.after(5) == ["🚨 Alert rules cannot be checked"]
    assert (await world.rules())[0]["status"] == "firing"
    assert await world.after(1, {"api": 9}) == ["✅ Resolved: Alert rules cannot be checked"]
    assert await world.after(1, {"api": 1}) == ["✅ Resolved: Many failures: api"]
    assert await world.after(1, {"api": 9}) == []  # starts to count again

    await world.after(5)
    assert (await client.delete(f"{RULES}/{found['id']}")).status_code == 204
    assert await world.after(1) == ["✅ Resolved: Many failures: api"]


async def test_broken_and_disabled_rules(client: httpx.AsyncClient, world: World) -> None:
    world.values = InvalidPanelQuery("parse error")
    refused = await client.post(RULES, json=rule())
    assert (refused.status_code, refused.json()["detail"]) == (400, "parse error")
    world.values = StackFailed("no answer")
    assert (await client.post(RULES, json=rule(minutes=0))).status_code == 204
    await world.after(0, InvalidPanelQuery("parse error"))
    (found,) = await world.rules()
    assert (found["status"], found["error"]) == ("failed", "parse error")
    await world.after(1, {"api": 9})
    assert len((await client.get("/api/v1/events?open_only=true")).json()) == 1
    world.values = StackFailed("no answer")  # turning it off works also now
    changed = {**rule(), "enabled": False}
    assert (await client.put(f"{RULES}/{found['id']}", json=changed)).status_code == 204
    await world.after(1, {"api": 9})
    assert (await world.rules())[0]["status"] == "off"
    assert (await client.get("/api/v1/events?open_only=true")).json() == []


async def test_channels_choose_by_level(client: httpx.AsyncClient, world: World) -> None:
    await world.add_channel(name="Everything")
    telegram = {
        "name": "Phone",
        "kind": "telegram",
        "bot_token": TOKEN,
        "chat_id": "-42",
        "min_level": "error",
    }
    assert (await client.post(f"{SETTINGS}/channels", json=telegram)).status_code == 204
    await client.post(RULES, json=rule(minutes=0))
    await client.post(RULES, json={**rule(minutes=0, severity="critical"), "name": "Down"})
    world.values = {"api": 9}
    await observability.check_alert_rules()
    await drain()
    assert len(world.sent) == 3
    ((url, body),) = [item for item in world.sent if "telegram" in item[0]]
    assert url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert (body["chat_id"], "Down: api" in body["text"]) == ("-42", True)

    text = (await client.get(SETTINGS)).text
    assert "secret" not in text
    webhook, phone = json.loads(text)["channels"]
    url = f"{SETTINGS}/channels/{phone['id']}"
    world.answer = httpx.Response(400, json={"description": "Bad Request: chat not found"})
    failed = await client.post(f"{url}/test")
    assert (failed.status_code, failed.json()["detail"]) == (
        502,
        "Phone answered 400: Bad Request: chat not found",
    )

    # Without a new token the old one stays; another kind needs its own secret.
    changed = {**telegram, "bot_token": None, "chat_id": "7"}
    assert (await client.put(url, json=changed)).status_code == 204
    world.answer, world.sent = httpx.Response(200), []
    assert (await client.post(f"{url}/test")).status_code == 204
    assert (TOKEN in world.sent[0][0], world.sent[0][1]["chat_id"]) == (True, "7")
    assert (await client.put(url, json={"name": "Phone", "kind": "webhook"})).status_code == 400
    assert (await client.put(url, json={**telegram, "bot_token": "1:a/../b"})).status_code == 422
    assert (await client.put(url, json={**telegram, "chat_id": ""})).status_code == 422
    assert (await client.delete(url)).status_code == 204
    assert (await client.delete(url)).status_code == 404
    assert [c["id"] for c in (await client.get(SETTINGS)).json()["channels"]] == [webhook["id"]]


async def test_pause_and_reminders(client: httpx.AsyncClient, world: World) -> None:
    await client.post(RULES, json=rule(minutes=0))
    assert await world.after(0, {"api": 9}) == []  # no channel yet
    until = (world.now + timedelta(hours=1)).isoformat()
    await world.policy(paused_until=until, remind_hours=2)
    await world.add_channel()
    assert await world.after(30, {"api": 9, "web": 9}) == []
    assert await world.after(10, {"api": 9}) == []  # web: nobody heard of it, so nobody hears that it is over
    assert await world.after(20) == ["⚠️ Many failures: api"]
    assert await world.after(119) == []
    assert await world.after(1) == ["⚠️ Still open: Many failures: api"]
    await world.policy(send_resolved=False)
    assert await world.after(1, {}) == []
    assert (await client.put(SETTINGS, json={"disk_percent": 10})).status_code == 422


async def test_new_errors_are_announced_together(client: httpx.AsyncClient, world: World) -> None:
    await world.add_channel()
    app, sdk = await make_sdk(client)

    async def announce(*events: dict[str, Any]) -> list[str]:
        if events:
            assert (await sdk.send(envelope(*events))).status_code == 200
        await observability.announce_issues()
        return await world.titles()

    label = f"{app['name']} ({app['environment']['project']['name']} / production)"
    assert await announce(failure()) == [f"🚨 New error in {label}"]
    assert await announce(failure()) == []
    assert await announce(failure("A"), failure("B", level="warning")) == [f"🚨 2 new errors in {label}"]
    assert await announce({"message": "hello", "level": "info"}) == []
    issue = next(i for i in (await client.get("/api/v1/errors")).json() if "ValueError" in i["title"])
    await client.put(f"/api/v1/errors/{issue['id']}/status", json={"status": "resolved"})
    assert await announce(failure()) == [f"🚨 New error in {label}"]
    await world.policy(new_errors=False)
    assert await announce(failure("C")) == []
    await world.policy(new_errors=True)
    assert await announce() == []


async def test_only_administrators_configure(client: httpx.AsyncClient, world: World) -> None:
    member = {"email": "m@example.com", "password": ADMIN["password"]}
    await client.post("/api/v1/users", json={**member, "role": "member"})
    await client.post(RULES, json=rule())
    (found,) = await world.rules()
    await client.post("/api/v1/auth/logout")
    assert (await client.get(RULES)).status_code == 401
    await client.post("/api/v1/auth/login", json=member)
    assert await world.rules() == []  # it belongs to no project of theirs
    for method, url in (
        ("POST", RULES), ("PUT", f"{RULES}/{found['id']}"), ("DELETE", f"{RULES}/{found['id']}"),
        ("GET", SETTINGS), ("PUT", SETTINGS), ("POST", f"{SETTINGS}/channels"),
    ):  # fmt: skip
        assert (await client.request(method, url, json=rule())).status_code == 403, (method, url)


def test_seeded_rules_follow_the_rules_of_the_api() -> None:
    from importlib import util
    from pathlib import Path

    (path,) = (Path(__file__).parents[1] / "migrations/versions").glob("*_alert_rules.py")
    spec = util.spec_from_file_location("seed", path)
    assert spec and spec.loader
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for item in module.RULES:
        assert AlertRuleIn.model_validate(item).content.model_dump(mode="json") == item["content"]


def test_a_rule_without_a_filter_is_capped() -> None:
    now = datetime(2026, 1, 1, tzinfo=clock.now().tzinfo)
    content = RuleContent("x", 0, minutes=0)
    first = RuleState().next(content, [({"n": str(n)}, 1) for n in range(50, 80)], now)
    second = first.next(content, [({"n": str(n)}, 1) for n in range(80)], now)
    assert len(first.breaches) == 20
    assert {b.key for b in first.breaches} == {b.key for b in second.breaches}


def test_values_are_readable() -> None:
    values = [
        (0.123, Unit.RATIO),
        (3 * 1024**3, Unit.BYTES),
        (-2048, Unit.BYTES),
        (0, Unit.STATE),
        (1234567, Unit.NUMBER),
    ]
    assert [format_value(*item) for item in values] == ["12.3%", "3 GB", "-2 KB", "Down", "1,234,567"]
