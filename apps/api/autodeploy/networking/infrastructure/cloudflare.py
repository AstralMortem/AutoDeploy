from typing import Any

import httpx

from autodeploy.networking.core.application.exceptions import DnsFailed, DnsRecordExists
from autodeploy.networking.core.application.ports import IDnsProvider
from autodeploy.networking.core.domain.entities import DnsRecord
from autodeploy.networking.core.domain.settings import CloudflareAccount
from autodeploy.shared.core.application.ports.cipher import ICipher


class CloudflareDns(IDnsProvider):
    def __init__(self, cipher: ICipher) -> None:
        self._cipher = cipher

    async def call(self, token: str, method: str, path: str, **options: Any) -> Any:
        try:
            async with httpx.AsyncClient(base_url="https://api.cloudflare.com/client/v4", timeout=20) as http:
                headers = {"Authorization": f"Bearer {token}"}
                response = await http.request(method, path, headers=headers, **options)
            data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise DnsFailed(f"Cloudflare is not reachable: {type(error).__name__}") from error
        if not data.get("success"):
            messages = "; ".join(str(e.get("message")) for e in data.get("errors", []))
            raise DnsFailed(f"Cloudflare answered {response.status_code}: {messages}")
        return data["result"]

    async def check_token(self, token: str) -> None:
        await self.call(token, "GET", "/zones", params={"per_page": 5})

    async def create_record(
        self, account: CloudflareAccount, hostname: str, address: str
    ) -> DnsRecord | None:
        token = self._cipher.decrypt(account.token)
        labels = hostname.split(".")
        for start in range(len(labels) - 1):
            zones = await self.call(token, "GET", "/zones", params={"name": ".".join(labels[start:])})
            if zones:
                break
        else:
            return None
        zone = zones[0]["id"]
        records = await self.call(token, "GET", f"/zones/{zone}/dns_records", params={"name": hostname})
        for record in records:
            if record["type"] in ("A", "AAAA", "CNAME"):
                if record["content"] == address:
                    return None  # correct already, and not ours
                raise DnsRecordExists(
                    f"Cloudflare already has another record: {record['type']} {record['content']}"
                )
        body = {
            "type": "AAAA" if ":" in address else "A",
            "name": hostname,
            "content": address,
            "proxied": account.proxied,
            "comment": "Managed by AutoDeploy",
        }
        created = await self.call(token, "POST", f"/zones/{zone}/dns_records", json=body)
        return DnsRecord(zone=zone, id=created["id"])

    async def delete_record(self, account: CloudflareAccount, record: DnsRecord) -> None:
        token = self._cipher.decrypt(account.token)
        await self.call(token, "DELETE", f"/zones/{record.zone}/dns_records/{record.id}")
