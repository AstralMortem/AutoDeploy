from typing import Any

import httpx
from pydantic import BaseModel

from autodeploy.core.crypto import decrypt
from autodeploy.core.errors import ConflictError, UpstreamError


class Cloudflare(BaseModel):
    """Stored in settings under "cloudflare"."""

    token: str  # encrypted
    proxied: bool = False


async def call(token: str, method: str, path: str, **options: Any) -> Any:
    try:
        async with httpx.AsyncClient(base_url="https://api.cloudflare.com/client/v4", timeout=20) as http:
            headers = {"Authorization": f"Bearer {token}"}
            response = await http.request(method, path, headers=headers, **options)
        data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise UpstreamError(f"Cloudflare is not reachable: {type(error).__name__}") from error
    if not data.get("success"):
        messages = "; ".join(str(e.get("message")) for e in data.get("errors", []))
        raise UpstreamError(f"Cloudflare answered {response.status_code}: {messages}")
    return data["result"]


async def create_record(settings: Cloudflare, hostname: str, address: str) -> tuple[str, str] | None:
    """Zone and record id of a new record, or None when the account does not manage this domain."""
    token = decrypt(settings.token)
    labels = hostname.split(".")
    for start in range(len(labels) - 1):
        zones = await call(token, "GET", "/zones", params={"name": ".".join(labels[start:])})
        if zones:
            break
    else:
        return None
    zone = zones[0]["id"]
    for record in await call(token, "GET", f"/zones/{zone}/dns_records", params={"name": hostname}):
        if record["type"] in ("A", "AAAA", "CNAME"):
            if record["content"] == address:
                return None  # correct already, and not ours
            raise ConflictError(
                f"Cloudflare already has another record: {record['type']} {record['content']}"
            )
    body = {
        "type": "AAAA" if ":" in address else "A",
        "name": hostname,
        "content": address,
        "proxied": settings.proxied,
        "comment": "Managed by AutoDeploy",
    }
    created = await call(token, "POST", f"/zones/{zone}/dns_records", json=body)
    return zone, created["id"]


async def delete_record(settings: Cloudflare, zone: str, record: str) -> None:
    await call(decrypt(settings.token), "DELETE", f"/zones/{zone}/dns_records/{record}")
