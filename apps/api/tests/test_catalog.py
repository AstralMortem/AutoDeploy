from pathlib import Path

import httpx

from autodeploy.github.presentation.catalog import list_entries
from tests.helpers import make_app
from tests.test_resources import installed


async def test_every_entry_can_be_installed(client: httpx.AsyncClient) -> None:
    await installed()
    entries = (await client.get("/api/v1/catalog")).json()
    assert {"postgres", "grafana"} <= {entry["id"] for entry in entries}
    for entry in entries:
        name = f"my-{entry['id']}"
        response = await client.post(f"/api/v1/catalog/{entry['id']}", json={"name": name})
        assert response.status_code == 202, response.text
        result = response.json()
        assert "$name" not in response.text
        project = (await client.get(f"/api/v1/projects/{result['project_id']}")).json()
        [application] = project["environments"][0]["applications"]
        assert (project["name"], application["name"]) == (name, name)
        url = f"/api/v1/applications/{application['id']}"
        variables = (await client.get(f"{url}/variables")).json()
        assert {item["name"] for item in variables if item["is_secret"]} == result["secrets"].keys()
        [deployment] = (
            await client.get("/api/v1/deployments", params={"application_id": application["id"]})
        ).json()
        assert deployment["status"] == "queued"


async def test_installing_never_changes_what_is_there(client: httpx.AsyncClient) -> None:
    app = await make_app(client)  # web
    body = {"name": "web", "environment_id": app["environment"]["id"]}
    refused = await client.post("/api/v1/catalog/grafana", json=body)
    assert (refused.status_code, "web already exists" in refused.text) == (409, True), refused.text
    added = await client.post("/api/v1/catalog/grafana", json={**body, "name": "charts"})
    assert added.json()["project_id"] == app["environment"]["project"]["id"]
    assert (await client.post("/api/v1/catalog/nothing", json={"name": "a"})).status_code == 404
    assert (await client.post("/api/v1/catalog/redis", json={"name": "redis"})).status_code == 422


def test_icons_are_in_the_panel() -> None:
    config = (Path(__file__).parents[2] / "web" / "nuxt.config.ts").read_text()
    for entry in list_entries():
        icon = entry.icon.removeprefix("i-")
        collection = "simple-icons" if icon.startswith("simple-icons") else "lucide"
        assert f"'{collection}:{icon.removeprefix(collection + '-')}'" in config, entry.id
