import gzip
import json
import zlib
from compression import zstd
from datetime import timedelta
from typing import Any
from uuid import UUID

import brotli  # type: ignore[import-untyped]
import httpx
import pytest

from autodeploy.observability.core.application.commands import PurgeIssuesCommand
from autodeploy.observability.core.application.handlers import errors
from autodeploy.observability.core.domain.reports import MAX_BYTES, read_report
from autodeploy.observability.infrastructure import repository
from autodeploy.observability.infrastructure.envelope import MAX_UNPACKED, PER_MINUTE
from autodeploy.observability.presentation import intake
from autodeploy.shared.infrastructure.crypto import FernetCipher
from autodeploy.unit_of_work import SAUnitOfWork
from tests.helpers import make_app


@pytest.fixture(autouse=True)
def fresh_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(intake, "_limit", intake.RateLimit())


def failure(kind: str = "ValueError", function: str = "pay", line: int = 7, **extra: Any) -> dict[str, Any]:
    frames = [
        {"filename": "lib.py", "function": "run", "lineno": 1, "in_app": False},
        {"filename": "shop/pay.py", "function": function, "lineno": line, "in_app": True,
         "context_line": "pay()", "vars": {"password": "hunter2", "amount": "5"}},
    ]  # fmt: skip
    error = {"type": kind, "value": f"order {line} failed", "stacktrace": {"frames": frames}}
    return {"event_id": "a" * 32, "platform": "python", "exception": {"values": [error]}, **extra}


def envelope(*events: dict[str, Any]) -> bytes:
    lines = [b"{}", b'{"type":"session"}', b"{}", b'{"type":"attachment","length":3}', b"a\nb"]
    for event in events:
        payload = json.dumps(event).encode()
        lines += [json.dumps({"type": "event", "length": len(payload)}).encode(), payload]
    return b"\n".join(lines)


class Sdk:
    def __init__(self, client: httpx.AsyncClient, dsn: str) -> None:
        parsed = httpx.URL(dsn)
        self.client, self.key, self.url = client, parsed.username, f"/api{parsed.path}/envelope/"

    async def send(self, body: bytes, key: str | None = None, **headers: str) -> httpx.Response:
        auth = {"X-Sentry-Auth": f"Sentry sentry_version=7, sentry_key={key or self.key}"}
        return await self.client.post(self.url, content=body, headers={**auth, **headers})


async def make_sdk(client: httpx.AsyncClient) -> tuple[dict[str, Any], Sdk]:
    app = await make_app(client)
    setup = (await client.get(f"/api/v1/applications/{app['id']}/errors/setup")).json()
    assert setup["dsn"].endswith(f"@ad-traefik/{UUID(app['id']).int}")
    assert setup["public_dsn"] is None
    return app, Sdk(client, setup["dsn"])


async def issues(client: httpx.AsyncClient, **params: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = (await client.get("/api/v1/errors", params=params)).json()
    return result


async def test_group_resolve_reopen(client: httpx.AsyncClient) -> None:
    app, sdk = await make_sdk(client)
    first = await sdk.send(envelope(failure(line=7, release="1"), failure(line=8, release="2")))
    assert first.status_code == 200, first.text
    assert "transaction" in first.headers["x-sentry-rate-limits"]
    await sdk.send(envelope(failure(function="refund")))
    found = await issues(client)
    assert [(item["count"], item["release"]) for item in found] == [(1, None), (2, "2")]
    issue = found[1]
    assert (issue["title"], issue["culprit"]) == ("ValueError: order 8 failed", "shop/pay.py in pay")
    assert (issue["application"], issue["place"]) == (
        app["name"],
        app["environment"]["project"]["name"] + " / production",
    )

    url = f"/api/v1/errors/{issue['id']}"
    details = (await client.get(url)).json()
    assert [event["content"]["release"] for event in details["events"]] == ["2", "1"]
    frame = details["events"][0]["content"]["exceptions"][0]["frames"][1]
    assert (frame["code"], frame["vars"]) == ("pay()", {"password": "[removed]", "amount": "5"})

    async def status(value: str) -> None:
        assert (await client.put(f"{url}/status", json={"status": value})).status_code == 204

    await status("resolved")
    assert len(await issues(client)) == 1
    await sdk.send(envelope(failure()))
    assert len(await issues(client)) == 2
    await status("ignored")
    await sdk.send(envelope(failure()))
    assert [item["count"] for item in await issues(client, status="ignored")] == [4]

    assert await issues(client, application_id=app["id"], environment_id=app["environment"]["id"])
    assert await issues(client, environment_id=app["id"]) == []


async def test_only_the_right_key_gets_in(client: httpx.AsyncClient) -> None:
    _, sdk = await make_sdk(client)
    _, other = await make_sdk(client)
    client.cookies.clear()
    body = envelope(failure())
    assert (await sdk.send(body, key=other.key)).status_code == 403
    assert (await client.post(sdk.url, content=body)).status_code == 403
    for number in ("0", "9" * 39, "x"):
        assert (await client.post(f"/api/{number}/envelope/?sentry_key={sdk.key}")).status_code == 403
    # A browser: the key in the URL, from another origin, without a login.
    foreign = {"Origin": "https://shop.example.com"}
    sent = await client.post(f"{sdk.url}?sentry_key={sdk.key}", content=body, headers=foreign)
    assert (sent.status_code, sent.headers["access-control-allow-origin"]) == (200, "*")
    assert (await client.post("/api/v1/auth/logout", headers=foreign)).status_code == 403
    assert (await client.get("/api/v1/errors")).status_code == 401


async def test_formats_and_limits(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _, sdk = await make_sdk(client)
    body = envelope(failure())
    packers = {"gzip": gzip.compress, "deflate": zlib.compress, "br": brotli.compress, "zstd": zstd.compress}
    bomb = b" " * (MAX_UNPACKED * 4)
    for name, pack in packers.items():
        assert (await sdk.send(pack(body), **{"Content-Encoding": name})).status_code == 200, name
        assert (await sdk.send(pack(bomb), **{"Content-Encoding": name})).status_code == 413, name
        assert (await sdk.send(b"damaged", **{"Content-Encoding": name})).status_code == 400, name
    assert (await issues(client))[0]["count"] == 4
    assert (await sdk.send(bomb)).status_code == 413
    assert (await sdk.send(b"{}\nnot json\n{}")).status_code == 400
    assert (await sdk.send(b'{}\n{"type":"event"}\n[1]')).status_code == 400

    monkeypatch.setattr(repository, "KEEP_EVENTS", 3)
    monkeypatch.setattr(repository, "KEEP_ISSUES", 2)
    await sdk.send(envelope(*[failure()] * 5, failure("A"), failure("B")))
    found = await issues(client)
    assert [item["title"].split(":")[0] for item in found] == ["B", "A"]
    await sdk.send(envelope(*[failure("B")] * 5))
    details = (await client.get(f"/api/v1/errors/{found[0]['id']}")).json()
    assert (details["issue"]["count"], len(details["events"])) == (6, 3)

    storm = await sdk.send(envelope(*[{}] * PER_MINUTE))
    assert (storm.status_code, storm.headers["retry-after"]) == (429, "60")

    async with SAUnitOfWork() as uow:
        await uow.issues.purge(errors.clock.now() - timedelta(days=1))
        await uow.commit()
    assert len(await issues(client)) == 2
    monkeypatch.setattr(errors, "KEEP_DAYS", 0)
    await errors.PurgeIssuesCommandHandler(SAUnitOfWork()).handle(PurgeIssuesCommand())
    assert await issues(client) == []


async def test_strange_events_are_stored(client: httpx.AsyncClient) -> None:
    """Whatever is inside, the application's error must not become ours."""
    _, sdk = await make_sdk(client)
    strange: list[Any] = [
        None,
        1,
        1e999,
        "a\0b\ud800",
        [],
        {},
        [None],
        {"values": 3},
        {"values": [{}]},
        2**70,
    ]
    names = ("exception", "logentry", "message", "level", "tags", "user", "request", "extra", "fingerprint",
             "breadcrumbs", "contexts", "sdk", "release", "platform", "transaction")  # fmt: skip
    for value in strange:
        assert (await sdk.send(envelope(dict.fromkeys(names, value)))).status_code == 200, value
        frame = dict.fromkeys(("filename", "function", "lineno", "vars", "pre_context", "module"), value)
        broken = {
            "exception": [{"type": value, "stacktrace": {"frames": [frame, value]}, "mechanism": value}]
        }
        assert (await sdk.send(envelope(broken))).status_code == 200, value
    for issue in await issues(client):
        assert (await client.get(f"/api/v1/errors/{issue['id']}")).status_code == 200


def test_grouping() -> None:
    def group(event: dict[str, Any]) -> str:
        return read_report(event).fingerprint

    assert group(failure(line=1)) == group(failure(line=2)) != group(failure("KeyError"))
    assert group({"message": "user 5 is gone"}) == group({"message": "user 77 is gone"})
    assert group({"message": "user 5 is gone"}) != group({"message": "user 5 is back"})
    chosen = {"fingerprint": ["{{ default }}", "eu"]}
    assert group(failure(**chosen)) == group(failure(line=9, **chosen)) != group(failure())
    assert group(failure(fingerprint=["x"])) == group(failure("KeyError", fingerprint=["x"]))


def test_large_events_keep_what_matters() -> None:
    frame = {"function": "f", "in_app": True, "context_line": "x" * 200, "pre_context": ["🐍" * 200] * 5,
             "post_context": ["y" * 200] * 5, "vars": {str(n): "v" * 500 for n in range(50)}}  # fmt: skip
    error = {"type": "E", "value": "v" * 5000, "stacktrace": {"frames": [frame] * 300}}
    event = {"exception": [error] * 20, "extra": {str(n): ["x" * 500] * 50 for n in range(50)}}
    content = read_report(event).content
    assert len(json.dumps(content, ensure_ascii=False).encode()) <= MAX_BYTES
    assert content["exceptions"][-1]["frames"][-1]["code"]


def test_key_survives_a_new_secret_key() -> None:
    old, new = "A" * 43 + "=", "B" * 43 + "="
    assert FernetCipher(old).sign("x") == FernetCipher(f"{new},{old}").sign("x")
