# syntax=docker/dockerfile:1
# One image, two commands: the API (default) and the worker.
# The result is the same for every CPU, so a release for arm64 does not emulate this step.
FROM --platform=$BUILDPLATFORM node:24-alpine AS web
WORKDIR /web
RUN corepack enable
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 NUXT_TELEMETRY_DISABLED=1
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/root/.local/share/pnpm/store pnpm install --frozen-lockfile --ignore-scripts
COPY apps/web ./
RUN pnpm generate

FROM python:3.14-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev

FROM python:3.14-slim AS api
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH=/app/.venv/bin:$PATH
WORKDIR /app
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=deps /app/.venv ./.venv
COPY apps/api/alembic.ini ./
COPY apps/api/migrations ./migrations
COPY apps/api/autodeploy ./autodeploy
COPY --from=web /web/.output/public ./web
USER app
EXPOSE 8000
# Only Traefik can reach this port, and it overwrites forwarded headers from clients.
CMD ["uvicorn", "autodeploy.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]

# The worker talks to the Docker socket, which is root on the host either way, so it runs as root.
FROM api AS worker
USER root
RUN apt-get update -qq && apt-get install -yqq --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=docker:29-cli /usr/local/bin/docker /usr/local/bin/
COPY --from=docker:29-cli /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/
CMD ["python", "-m", "autodeploy.worker"]
