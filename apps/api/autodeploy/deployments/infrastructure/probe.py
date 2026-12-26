import asyncio

import httpx

from autodeploy.deployments.core.application.ports import IHealthProbe


class NetworkProbe(IHealthProbe):
    async def check(self, address: str, port: int, path: str | None) -> str:
        try:
            if path is None:
                _, writer = await asyncio.wait_for(asyncio.open_connection(address, port), 3)
                writer.close()
                return ""
            async with httpx.AsyncClient(timeout=5) as http:
                response = await http.get(f"http://{address}:{port}{path}")
            return "" if response.status_code < 400 else f"{path} answered {response.status_code}"
        except (OSError, TimeoutError, httpx.HTTPError) as error:
            return str(error) or type(error).__name__
