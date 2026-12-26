import asyncio
import hashlib
import socket

import httpx

from autodeploy.networking.core.application.ports import IDomainVerifier

PATH = "/.well-known/autodeploy"


class HttpDomainVerifier(IDomainVerifier):
    def __init__(self, secret_keys: str) -> None:
        self._secret_keys = secret_keys

    def fingerprint(self) -> str:
        oldest = self._secret_keys.split(",")[-1]  # stays the same when a new key is added
        return hashlib.sha256(b"installation" + oldest.encode()).hexdigest()[:32]

    async def check(self, hostname: str, server_ip: str | None) -> str:
        try:
            found = await asyncio.get_running_loop().getaddrinfo(hostname, 80, type=socket.SOCK_STREAM)
        except OSError:
            return "No DNS record yet"
        addresses = sorted({str(entry[4][0]) for entry in found})
        if server_ip in addresses:
            return ""
        # A proxy such as Cloudflare hides our address, so ask whoever answers.
        try:
            async with httpx.AsyncClient(timeout=5) as http:
                response = await http.get(f"http://{hostname}{PATH}")
            if response.text == self.fingerprint():
                return ""
        except httpx.HTTPError:
            pass
        return f"DNS points to {', '.join(addresses[:4])}, which does not lead to this server"
