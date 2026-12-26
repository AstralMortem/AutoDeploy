from collections.abc import Callable
from typing import Any

from fastapi import Depends


def provide[H](build: Callable[[], H]) -> Any:
    """`Annotated[Handler, provide(build)]`. Async, because FastAPI runs plain functions in a thread."""

    async def dependency() -> H:
        return build()

    return Depends(dependency)
