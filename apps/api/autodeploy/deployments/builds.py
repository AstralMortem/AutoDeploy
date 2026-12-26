"""Clone a repository and build its image. Worker only.

Everything in the repository is untrusted: it is never executed here, only sent to the BuildKit
container (docs/adr.md, decision 6). Subprocesses get a minimal environment, without our secrets.
"""

import asyncio
import base64
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from autodeploy.core.config import get_config
from autodeploy.core.errors import AppError
from autodeploy.projects.schemas import AppConfig

BUILDER = "ad-builder"
GIT_PROTOCOLS = "https"

BUILDKIT_CONFIG = """
[worker.oci]
  gc = true
  maxUsedSpace = "{cache}"
"""

STATIC_SERVER = r"""
FROM nginx:alpine
COPY <<'NGINX' /etc/nginx/conf.d/default.conf
server {
  listen 80;
  root /usr/share/nginx/html;
  location / { try_files $uri $uri/ $uri.html /index.html =404; }
}
NGINX
"""


class BuildError(AppError):
    pass


@dataclass(frozen=True)
class Commit:
    sha: str
    message: str


async def _run(
    *command: str, on_line: Callable[[str], None], cwd: Path | None = None, env: dict[str, str] | None = None
) -> int:
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=cwd,
        env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/root"), **(env or {})},
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        limit=1024**2,
    )
    assert process.stdout
    try:
        while True:
            try:
                line = await process.stdout.readline()
            except ValueError:
                on_line("(line too long)")
                continue
            if not line:
                return await process.wait()
            on_line(line.decode(errors="replace").rstrip())
    finally:
        if process.returncode is None:  # cancelled or timed out
            process.kill()
            await process.wait()


async def clone(
    url: str, ref: str, token: str | None, target: Path, on_line: Callable[[str], None]
) -> Commit:
    """Fetch one commit, without history."""
    env = {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ALLOW_PROTOCOL": GIT_PROTOCOLS,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    if token:
        # Through the environment: arguments show up in process lists, and a URL is stored in .git/config.
        credentials = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env |= {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {credentials}",
        }
    target.mkdir()
    output: list[str] = []
    for arguments in (
        ("init", "--quiet"),
        ("fetch", "--quiet", "--depth=1", "--no-tags", "--", url, ref),
        ("-c", "advice.detachedHead=false", "checkout", "--quiet", "FETCH_HEAD"),
    ):
        if await _run("git", *arguments, on_line=on_line, cwd=target, env=env):
            raise BuildError(f"Could not fetch {ref} from {url}")
    await _run("git", "log", "-1", "--format=%H%n%B", on_line=output.append, cwd=target, env=env)
    shutil.rmtree(target / ".git")  # not part of the build, and a static site would publish it
    return Commit(sha=output[0], message="\n".join(output[1:]).strip())


def _inside(root: Path, relative: str) -> Path:
    """Resolve a path from the repository, refusing symlinks that lead out of it."""
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise BuildError(f"{relative} is outside the repository")
    return path


def _static_dockerfile(config: AppConfig) -> str:
    output = config.static_output.strip("/") or "."
    if not config.build_command:
        return f"{STATIC_SERVER}COPY {output} /usr/share/nginx/html\n"
    return (
        "FROM node:24-alpine AS build\nWORKDIR /src\nRUN corepack enable\n"
        "ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 CI=1\nCOPY . .\n"
        f"RUN <<'BUILD_COMMAND'\nset -e\n{config.build_command}\nBUILD_COMMAND\n"
        f"{STATIC_SERVER}COPY --from=build /src/{output} /usr/share/nginx/html\n"
    )


async def _ensure_builder(work: Path, on_line: Callable[[str], None]) -> None:
    async def exists() -> bool:
        return await _run("docker", "buildx", "inspect", BUILDER, on_line=lambda _: None) == 0

    if await exists():
        return
    limits = get_config()
    settings = work / "buildkitd.toml"
    settings.write_text(BUILDKIT_CONFIG.format(cache=limits.build_cache))
    options = (
        f"memory={limits.build_memory_mb}m",
        f"memory-swap={limits.build_memory_mb}m",
        "cpu-period=100000",
        f"cpu-quota={int(limits.build_cpus * 100_000)}",
        "restart-policy=unless-stopped",
    )
    arguments = [part for option in options for part in ("--driver-opt", option)]
    on_line("Creating the build container")
    created = await _run(
        *("docker", "buildx", "create", "--name", BUILDER, "--driver", "docker-container"),
        *(*arguments, "--buildkitd-config", str(settings)),
        on_line=on_line,
    )
    if created and not await exists():  # another build may have created it at the same time
        raise BuildError("Could not create the build container")


async def build(
    config: AppConfig,
    source: Path,
    image: str,
    labels: dict[str, str],
    arguments: dict[str, str],
    secrets: dict[str, str],
    on_line: Callable[[str], None],
) -> None:
    """Build `image`. `arguments` may end up in its history; `secrets` never do."""
    work = source.parent
    context = _inside(source, config.build_context)
    if not context.is_dir():
        raise BuildError(f"{config.build_context} is not a directory in the repository")
    _inside(source, f"{config.build_context}/.dockerignore")  # read by our side of the build, so check it too
    if config.build_strategy == "static":
        dockerfile = work / "Dockerfile"
        dockerfile.write_text("# syntax=docker/dockerfile:1\n" + _static_dockerfile(config))
    else:
        dockerfile = _inside(source, f"{config.build_context}/{config.dockerfile_path}")
        if not dockerfile.is_file():
            raise BuildError(f"{config.dockerfile_path} does not exist in {config.build_context}")
    await _ensure_builder(work, on_line)

    command = ["docker", "buildx", "build", "--builder", BUILDER, "--load", "--progress", "plain"]
    command += ["--provenance=false", "--tag", image, "--file", str(dockerfile)]
    for name, value in labels.items():
        command += ["--label", f"{name}={value}"]
    for name, value in arguments.items():
        command += ["--build-arg", f"{name}={value}"]
    for name, value in secrets.items():
        file = work / f"secret-{name}"
        file.touch(mode=0o600)
        file.write_text(value)
        command += ["--secret", f"id={name},src={file}"]
    minutes = get_config().build_timeout_minutes
    try:
        async with asyncio.timeout(minutes * 60):
            code = await _run(*command, str(context), on_line=on_line)
    except TimeoutError:
        raise BuildError(f"The build took longer than {minutes} minutes") from None
    if code:
        raise BuildError("The build failed, see the log")
