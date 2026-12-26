import asyncio

import httpx

from autodeploy.identity.core.application.handlers.sessions import MAX_FAILURES
from tests.conftest import ADMIN

SETUP = {"token": "setup-token", **ADMIN}


async def replay(client: httpx.AsyncClient, cookies: dict[str, str]) -> httpx.Response:
    client.cookies.clear()
    client.cookies.update(cookies)
    return await client.get("/api/v1/auth/me")


async def test_setup_needs_the_token_and_runs_once(anonymous: httpx.AsyncClient) -> None:
    assert (await anonymous.get("/api/v1/setup")).json()["needed"] is True
    assert (await anonymous.post("/api/v1/setup", json={**SETUP, "token": "guess"})).status_code == 403

    results = await asyncio.gather(
        *(anonymous.post("/api/v1/setup", json={**SETUP, "email": f"a{i}@example.com"}) for i in range(3))
    )
    assert sorted(r.status_code for r in results) == [201, 409, 409]
    assert (await anonymous.get("/api/v1/setup")).json()["needed"] is False


async def test_login_logout(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/auth/me")).json()["role"] == "admin"
    stolen = dict(client.cookies)
    await client.post("/api/v1/auth/logout")
    assert (await replay(client, stolen)).status_code == 401
    client.cookies.clear()
    response = await client.post("/api/v1/auth/login", json={**ADMIN, "email": "ADMIN@example.com"})
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]


async def test_login_is_rate_limited(client: httpx.AsyncClient) -> None:
    wrong = {**ADMIN, "password": "nope"}
    for _ in range(MAX_FAILURES["email"]):
        assert (await client.post("/api/v1/auth/login", json=wrong)).status_code == 401
    assert (await client.post("/api/v1/auth/login", json=ADMIN)).status_code == 429


async def test_members_cannot_administer(client: httpx.AsyncClient) -> None:
    member = {"email": "m@example.com", "password": "another long one", "role": "member"}
    assert (await client.post("/api/v1/users", json=member)).status_code == 201
    await client.post("/api/v1/auth/login", json=member)
    assert (await client.get("/api/v1/users")).status_code == 403
    assert (await client.put("/api/v1/settings", json={})).status_code == 403
    assert (await client.get("/api/v1/settings")).status_code == 200


async def test_last_admin_is_protected(client: httpx.AsyncClient) -> None:
    me = (await client.get("/api/v1/auth/me")).json()["id"]
    assert (await client.delete(f"/api/v1/users/{me}")).status_code == 409
    assert (await client.patch(f"/api/v1/users/{me}", json={"role": "member"})).status_code == 409


async def test_password_change_ends_other_sessions(client: httpx.AsyncClient) -> None:
    other = dict(client.cookies)
    await client.post("/api/v1/auth/login", json=ADMIN)
    body = {"current": ADMIN["password"], "new": "a brand new password"}
    assert (await client.post("/api/v1/auth/password", json=body)).status_code == 204
    assert (await client.get("/api/v1/auth/me")).status_code == 200
    client.cookies.clear()
    assert (await replay(client, other)).status_code == 401


async def test_cross_origin_writes_are_refused(client: httpx.AsyncClient) -> None:
    evil = {"origin": "https://evil.test"}
    assert (await client.post("/api/v1/auth/logout", headers=evil)).status_code == 403
    same = {"origin": "http://panel.test"}
    assert (await client.post("/api/v1/auth/logout", headers=same)).status_code == 204


async def test_validation_errors_do_not_echo_input(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/users", json={"email": "x", "password": "hunter2", "role": "admin"})
    assert response.status_code == 422
    assert "hunter2" not in response.text


async def test_every_api_route_needs_a_session(anonymous: httpx.AsyncClient) -> None:
    public = {"/api/v1/setup", "/api/v1/auth/login"}
    app = anonymous._transport.app  # type: ignore[attr-defined]
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        if path in public:
            continue
        for method in operations:
            url = path.replace("{", "").replace("}", "")
            response = await anonymous.request(method, url, json={})
            assert response.status_code in (401, 422), f"{method} {path} answered {response.status_code}"
            if response.status_code == 401:
                checked += 1
    assert checked > 5
