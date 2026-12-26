"""Read-only queries to Loki, Prometheus and Tempo. They have no login: only the platform reaches them."""

from typing import Any

import httpx

from autodeploy.core.config import get_config
from autodeploy.core.errors import ConflictError, UpstreamError

LOKI = "http://obs-loki:3100"
PROMETHEUS = "http://obs-prometheus:9090"
TEMPO = "http://obs-tempo:3200"


async def get(url: str, **params: Any) -> Any:
    if not get_config().observability:
        raise ConflictError("The observability stack is not installed")
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            response = await http.get(url, params=params)
    except httpx.HTTPError as error:
        raise UpstreamError(f"The observability stack is not reachable: {type(error).__name__}") from error
    if response.is_error:
        raise UpstreamError(f"The observability stack answered {response.status_code}: {response.text[:200]}")
    return response.json()
