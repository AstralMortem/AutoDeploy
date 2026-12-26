"""Traefik dynamic configuration, one file per owner. Traefik watches the directory.

Files are JSON with a .yml name: JSON is valid YAML, and the standard library writes it.
"""

import json
from pathlib import Path
from typing import Any

from autodeploy.core.config import get_config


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


def write_platform(domain: str | None) -> None:
    """The panel itself. Without a domain it answers on any host that no application claims."""
    config = http_routes("platform", [(domain, True)] if domain else [], "http://api:8000")
    if not domain:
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
