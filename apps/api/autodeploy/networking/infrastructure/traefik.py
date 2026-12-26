"""Traefik dynamic configuration, one file per owner. Traefik watches the directory.

Files are JSON with a .yml name: JSON is valid YAML, and the standard library writes it.
"""

import json
from pathlib import Path
from typing import Any

from autodeploy.networking.core.application.ports import IRoutes
from autodeploy.networking.infrastructure.verifier import PATH


class TraefikRoutes(IRoutes):
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def publish(self, owner: str, hosts: list[tuple[str, bool]], url: str) -> None:
        self._write(owner, _http_routes(owner, hosts, url))

    def publish_platform(self, domain: str | None, verified: bool) -> None:
        config = _http_routes("platform", [(domain, True)] if domain and verified else [], "http://api:8000")
        config["http"]["routers"]["verify"] = {
            "rule": f"Path(`{PATH}`)",
            "priority": 100_000,
            "service": "platform",
            "entryPoints": ["web"],
        }
        # How applications reach the receiver of errors, through the network they share with Traefik.
        config["http"]["routers"]["errors"] = {
            "rule": "Host(`ad-traefik`) && PathRegexp(`^/api/[0-9]+/envelope/$`)",
            "priority": 100_000,
            "service": "platform",
            "entryPoints": ["web"],
        }
        if not (domain and verified):
            config["http"]["routers"]["platform"] = {
                "rule": "PathPrefix(`/`)",
                "priority": 1,
                "service": "platform",
                "entryPoints": ["web"],
            }
        config["http"]["middlewares"] = {
            "https-redirect": {"redirectScheme": {"scheme": "https", "permanent": True}}
        }
        self._write("platform", config)

    def remove(self, owner: str) -> None:
        (self._directory / f"{owner}.yml").unlink(missing_ok=True)

    def keep_only(self, owners: set[str]) -> None:
        for path in self._directory.glob("*.yml"):
            if path.stem not in owners:
                path.unlink()

    def _write(self, owner: str, content: dict[str, Any]) -> None:
        """Write atomically, and only when something changed, so Traefik does not reload for nothing."""
        path = self._directory / f"{owner}.yml"
        body = json.dumps(content, indent=2, sort_keys=True)
        if path.exists() and path.read_text() == body:
            return
        temporary = path.with_suffix(".tmp")
        temporary.write_text(body)
        temporary.replace(path)


def _http_routes(name: str, hosts: list[tuple[str, bool]], url: str) -> dict[str, Any]:
    """HTTPS hosts redirect from plain HTTP."""
    routers: dict[str, Any] = {}
    for index, (host, https) in enumerate(hosts):
        rule = f"Host(`{host}`)"
        plain = {"rule": rule, "service": name, "entryPoints": ["web"]}
        if https:
            routers[f"{name}-{index}-tls"] = {
                "rule": rule,
                "service": name,
                "entryPoints": ["websecure"],
                "tls": {"certResolver": "letsencrypt"},
            }
            plain["middlewares"] = ["https-redirect@file"]
        routers[f"{name}-{index}"] = plain
    return {"http": {"routers": routers, "services": {name: {"loadBalancer": {"servers": [{"url": url}]}}}}}
