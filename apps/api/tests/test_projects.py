import httpx
import pytest
from sqlalchemy import select

from autodeploy.projects.core.domain.env_file import parse_env
from autodeploy.projects.core.domain.exceptions import InvalidEnvFile
from autodeploy.projects.infrastructure.orm import VariableORM
from autodeploy.shared.infrastructure.db.session import session_scope
from tests.helpers import make_app


async def test_config_is_validated_as_a_whole(client: httpx.AsyncClient) -> None:
    app = await make_app(client, health_path="/")
    url = f"/api/v1/applications/{app['id']}"
    assert (await client.patch(url, json={"memory_mb": 256})).json()["memory_mb"] == 256
    # The path stays, so removing only the port is inconsistent.
    response = await client.patch(url, json={"port": None})
    assert response.status_code == 400
    assert "needs a port" in response.text
    volumes = [{"name": "data", "path": "/data"}]
    assert (await client.patch(url, json={"volumes": volumes})).status_code == 400
    assert (await client.patch(url, json={"volumes": volumes, "strategy": "recreate"})).status_code == 200
    # Unknown and protected fields are ignored, not written.
    assert (await client.patch(url, json={"runtime_status": "running"})).json()["runtime_status"] == "none"


@pytest.mark.parametrize("name", ["postgres", "Web", "a_b", "-a", "a-", "", "a" * 41])
async def test_bad_names(client: httpx.AsyncClient, name: str) -> None:
    app = await make_app(client)
    url = f"/api/v1/environments/{app['environment']['id']}/applications"
    assert (await client.post(url, json={"name": name, "image": "nginx"})).status_code == 422


async def test_delete_is_refused_while_in_use(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    environment = app["environment"]
    response = await client.delete(f"/api/v1/projects/{environment['project']['id']}")
    assert response.status_code == 409
    assert "web" in response.json()["detail"]
    assert (await client.delete(f"/api/v1/environments/{environment['id']}")).status_code == 409


async def test_secrets_are_encrypted_and_never_returned(client: httpx.AsyncClient) -> None:
    app = await make_app(client)
    url = f"/api/v1/applications/{app['id']}/variables"
    body = [
        {"name": "TOKEN", "value": "s3cret-value", "is_secret": True},
        {"name": "MODE", "value": "fast", "is_secret": False},
    ]
    assert (await client.put(url, json=body)).status_code == 204
    listed = await client.get(url)
    assert listed.json() == [
        {"name": "MODE", "value": "fast", "is_secret": False, "is_build": False},
        {"name": "TOKEN", "value": None, "is_secret": True, "is_build": False},
    ]
    async with session_scope() as session:
        rows = (await session.scalars(select(VariableORM.value))).all()
    assert not any("s3cret" in value or "fast" in value for value in rows)

    # None keeps the stored secret, but cannot reveal it by turning it into a plain variable.
    assert (await client.put(url, json=[{"name": "TOKEN", "value": None}])).status_code == 204
    assert (
        await client.put(url, json=[{"name": "TOKEN", "value": None, "is_secret": False}])
    ).status_code == 400
    assert [v["name"] for v in (await client.get(url)).json()] == ["TOKEN"]


def test_parse_env() -> None:
    text = """
# comment
A=1
export B = "two words"
C='single $x'
D=value # trailing comment
E="line\\nbreak"
F=
URL=https://x.test/#anchor
"""
    assert parse_env(text) == {
        "A": "1",
        "B": "two words",
        "C": "single $x",
        "D": "value",
        "E": "line\nbreak",
        "F": "",
        "URL": "https://x.test/#anchor",
    }
    with pytest.raises(InvalidEnvFile, match="Line 1"):
        parse_env("not a variable")
