import asyncio
import os
from pathlib import Path
from typing import IO

from autodeploy.shared.core.application.exceptions import UpstreamFailed


async def run(
    *command: str,
    stdin: IO[bytes] | bytes | None = None,
    stdout: IO[bytes] | None = None,
    env: dict[str, str] | None = None,
) -> bytes:
    """Returns the output, unless it goes to a file."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE if isinstance(stdin, bytes) else stdin or asyncio.subprocess.DEVNULL,
        stdout=stdout or asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, **env} if env else None,
    )
    try:
        output, errors = await process.communicate(stdin if isinstance(stdin, bytes) else None)
    except asyncio.CancelledError:
        process.kill()
        raise
    if process.returncode:
        raise UpstreamFailed(f"{command[0]} failed: {errors.decode(errors='replace')[-500:]}")
    return output or b""


async def dump_postgres(container: str, user: str, database: str, target: Path) -> None:
    with target.open("wb") as file:
        await run(
            "docker", "exec", container, "pg_dump", "-U", user, "-Fc", "--create", database, stdout=file
        )
    with target.open("rb") as file:  # read all of it back, without a database
        await run("docker", "exec", "-i", container, "sh", "-c", "pg_restore -f /dev/null", stdin=file)
