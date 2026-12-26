import asyncio
import hashlib
import socket

import httpx

from autodeploy.core.config import get_config

PATH = "/.well-known/autodeploy"


def fingerprint() -> str:
    """Identifies this installation without revealing anything."""
    return hashlib.sha256(b"installation" + get_config().secret_key.split(",")[-1].encode()).hexdigest()[:32]


async def check(hostname: str, server_ip: str | None) -> str:
    """Empty when the hostname leads here, otherwise what is wrong."""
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
        if response.text == fingerprint():
            return ""
    except httpx.HTTPError:
        pass
    return f"DNS points to {', '.join(addresses[:4])}, which does not lead to this server"
