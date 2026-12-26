"""Traefik dynamic configuration, one file per owner. Traefik watches the directory.

Files are JSON with a .yml name: JSON is valid YAML, and the standard library writes it.
"""

import json
from pathlib import Path
from typing import Any

from autodeploy.core.config import get_config
from autodeploy.networking.verify import PATH


def _directory() -> Path:
    return get_config().traefik_dir


def write_file(name: str, content: dict[str, Any]) -> None:
    """Write atomically, and only when something changed, so Traefik does not reload for nothing."""
    path = _directory() / f"{name}.yml"
    body = json.dumps(content, indent=2, sort_keys=True)
    if path.exists() and path.read_text() == body:
        return
    temporary = path.with_suffix(".tmp")
    temporary.write_text(body)
    temporary.replace(path)


def remove_file(name: str) -> None:
    (_directory() / f"{name}.yml").unlink(missing_ok=True)


def keep_only(names: set[str]) -> None:
    for path in _directory().glob("*.yml"):
        if path.stem not in names:
            path.unlink()


def http_routes(name: str, hosts: list[tuple[str, bool]], url: str) -> dict[str, Any]:
    """Routes for `hosts` (hostname, https) to `url`. HTTPS hosts redirect from plain HTTP."""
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


def write_platform(domain: str | None, verified: bool) -> None:
    """The panel. Until its domain is verified it answers, over HTTP, on any host no application claims."""
    config = http_routes("platform", [(domain, True)] if domain and verified else [], "http://api:8000")
    config["http"]["routers"]["verify"] = {
        "rule": f"Path(`{PATH}`)",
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
    write_file("platform", config)
