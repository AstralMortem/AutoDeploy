"""The schema behind /api/docs, and who gets to see it."""

import httpx

from tests.test_api_access import new_token


async def test_every_operation_is_described(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/api/openapi.json")).json()
    operations = [item for path in schema["paths"].values() for item in path.values()]
    assert len(operations) > 100
    assert [o["operationId"] for o in operations if not (o.get("summary") and o.get("description"))] == []
    assert {tag for o in operations for tag in o["tags"]} == {tag["name"] for tag in schema["tags"]}


async def test_schema_knows_our_login_and_errors(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/api/openapi.json")).json()
    assert schema["components"]["securitySchemes"]["ApiToken"]["scheme"] == "bearer"
    assert "HTTPValidationError" not in str(schema)
    deploy = schema["paths"]["/api/v1/applications/{application_id}/deployments"]["post"]
    assert deploy["security"] == [{"ApiToken": []}]
    assert list(deploy["responses"]) == ["202", "400", "401", "403", "404", "422"]
    names = set(schema["components"]["schemas"])
    used = {part.split('"')[0].split("'")[0] for part in str(schema).split("#/components/schemas/")[1:]}
    assert used <= names


async def test_docs_open_for_everybody_but_the_schema_does_not(client: httpx.AsyncClient) -> None:
    headers = await new_token(client, read_only=True)
    client.cookies.clear()
    page = await client.get("/api/docs")
    assert page.status_code == 200 and "swagger-ui" in page.text
    assert "/api/v1/" not in page.text
    assert (await client.get("/api/openapi.json")).status_code == 401
    assert (await client.get("/api/openapi.json", headers=headers)).status_code == 200
