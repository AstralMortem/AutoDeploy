"""Clone a repository and build its image. Worker only.

Everything in the repository is untrusted: it is never executed here, only sent to the BuildKit
container (docs/adr.md, decision 6). Subprocesses get a minimal environment, without our secrets.
"""

import asyncio
import base64
import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from autodeploy.deployments.core.application.exceptions import BuildFailed
from autodeploy.deployments.core.application.ports import IBuilder, IWorkspace, OnLine
from autodeploy.deployments.core.domain.entities import Commit
from autodeploy.projects.core.domain.enums import BuildStrategy
from autodeploy.projects.core.domain.value_objects import AppConfig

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

# Reads the repository and writes a build plan, which the same image then builds as a BuildKit frontend.
RAILPACK = "ghcr.io/railwayapp/railpack-frontend:v0.46.2"


@dataclass(frozen=True)
class BuildLimits:
    """Of the shared BuildKit container. Memory, CPU and cache apply when it is created."""

    memory_mb: int
    cpus: float
    cache: str
    timeout_minutes: int


async def _run(
    *command: str, on_line: OnLine, cwd: Path | None = None, env: dict[str, str] | None = None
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


async def clone(url: str, ref: str, token: str | None, target: Path, on_line: OnLine) -> Commit:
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
            raise BuildFailed(f"Could not fetch {ref} from {url}")
    await _run("git", "log", "-1", "--format=%H%n%B", on_line=output.append, cwd=target, env=env)
    shutil.rmtree(target / ".git")  # not part of the build, and a static site would publish it
    return Commit(sha=output[0], message="\n".join(output[1:]).strip())


def _inside(root: Path, relative: str) -> Path:
    """Resolve a path from the repository, refusing symlinks that lead out of it."""
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise BuildFailed(f"{relative} is outside the repository")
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


def _plan_dockerfile(config: AppConfig, names: list[str]) -> str:
    """Planning runs tools on files of the repository, so it happens in the build container too."""
    mounts = "".join(f"--mount=type=secret,id={name},env={name} " for name in names)
    options = "".join(f" --env {name}" for name in names)
    if not config.start_command:
        options += " --error-missing-start"
    return (
        f"FROM {RAILPACK} AS plan\nCOPY . /src\n"
        "ARG VARIABLES_HASH\n"  # a changed secret alone would not run the next step again
        f"RUN {mounts}/railpack prepare /src --plan-out /plan.json{options}\n"
        "FROM scratch\nCOPY --from=plan /plan.json /\n"
    )


async def _ensure_builder(work: Path, limits: BuildLimits, on_line: OnLine) -> None:
    async def exists() -> bool:
        return await _run("docker", "buildx", "inspect", BUILDER, on_line=lambda _: None) == 0

    if await exists():
        return
    settings = work / "buildkitd.toml"
    settings.write_text(BUILDKIT_CONFIG.format(cache=limits.cache))
    options = (
        f"memory={limits.memory_mb}m",
        f"memory-swap={limits.memory_mb}m",
        "cpu-period=100000",
        f"cpu-quota={int(limits.cpus * 100_000)}",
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
        raise BuildFailed("Could not create the build container")


async def build(
    config: AppConfig,
    source: Path,
    image: str,
    labels: dict[str, str],
    arguments: dict[str, str],
    secrets: dict[str, str],
    limits: BuildLimits,
    on_line: OnLine,
) -> None:
    """Build `image`. `arguments` may end up in its history; `secrets` never do."""
    work = source.parent
    context = _inside(source, config.build_context)
    if not context.is_dir():
        raise BuildFailed(f"{config.build_context} is not a directory in the repository")
    _inside(source, f"{config.build_context}/.dockerignore")  # read by our side of the build, so check it too
    dockerfile = work / "Dockerfile"
    if config.build_strategy is BuildStrategy.AUTO:
        # Railpack takes every variable as a secret, and leaves them out of the image.
        secrets, arguments = arguments | secrets, {}
        dockerfile.write_text("# syntax=docker/dockerfile:1\n" + _plan_dockerfile(config, sorted(secrets)))
    elif config.build_strategy is BuildStrategy.STATIC:
        dockerfile.write_text("# syntax=docker/dockerfile:1\n" + _static_dockerfile(config))
    else:
        dockerfile = _inside(source, f"{config.build_context}/{config.dockerfile_path}")
        if not dockerfile.is_file():
            raise BuildFailed(f"{config.dockerfile_path} does not exist in {config.build_context}")
    await _ensure_builder(work, limits, on_line)

    command = ["docker", "buildx", "build", "--builder", BUILDER, "--progress", "plain", "--provenance=false"]
    result = ["--load", "--tag", image]
    for name, value in labels.items():
        result += ["--label", f"{name}={value}"]
    for name, value in arguments.items():
        command += ["--build-arg", f"{name}={value}"]
    for name, value in secrets.items():
        file = work / f"secret-{name}"
        file.touch(mode=0o600)
        file.write_text(value)
        command += ["--secret", f"id={name},src={file}"]
    minutes = limits.timeout_minutes
    try:
        async with asyncio.timeout(minutes * 60):
            if config.build_strategy is BuildStrategy.AUTO:
                digest = hashlib.sha256(json.dumps(secrets, sort_keys=True).encode()).hexdigest()
                plan = ("--file", str(dockerfile), "--output", f"type=local,dest={work / 'plan'}")
                hashed = ("--build-arg", f"VARIABLES_HASH={digest}")
                if await _run(*command, *plan, *hashed, str(context), on_line=on_line):
                    raise BuildFailed("Could not work out how to build this repository, see the log")
                dockerfile = work / "plan" / "plan.json"
                command += [
                    "--build-arg",
                    f"BUILDKIT_SYNTAX={RAILPACK}",
                    "--build-arg",
                    f"secrets-hash={digest}",
                ]
            code = await _run(*command, *result, "--file", str(dockerfile), str(context), on_line=on_line)
    except TimeoutError:
        raise BuildFailed(f"The build took longer than {minutes} minutes") from None
    if code:
        raise BuildFailed("The build failed, see the log")


class _Workspace(IWorkspace):
    def __init__(self, directory: Path, limits: BuildLimits) -> None:
        self._source = directory / "source"
        self._limits = limits

    async def clone(self, url: str, ref: str, token: str | None, on_line: OnLine) -> Commit:
        return await clone(url, ref, token, self._source, on_line)

    async def build(
        self,
        config: AppConfig,
        image: str,
        *,
        labels: dict[str, str],
        arguments: dict[str, str],
        secrets: dict[str, str],
        on_line: OnLine,
    ) -> None:
        await build(config, self._source, image, labels, arguments, secrets, self._limits, on_line)


class BuildKitBuilder(IBuilder):
    def __init__(self, limits: BuildLimits) -> None:
        self._limits = limits

    @asynccontextmanager
    async def workspace(self) -> AsyncIterator[IWorkspace]:
        with tempfile.TemporaryDirectory(prefix="ad-build-") as directory:
            yield _Workspace(Path(directory), self._limits)
