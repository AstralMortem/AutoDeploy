# Implementation plan

Revised from the original "Self-Hosted PaaS Platform" plan after inspecting the observability
repository (commit `4854c51`), which phase 12 moved into this one. This file is the source of truth for scope and progress.

## Goal

A developer installs the platform on one server, connects GitHub, picks a FastAPI repo, ticks
Postgres + Redis + RabbitMQ, adds a Celery worker, sets variables, connects a domain and deploys.
The platform builds, provisions, injects credentials, routes, issues TLS, collects telemetry,
redeploys on push and rolls back.

Hard rules: single installation (no tenancy), no Kubernetes, Nuxt UI v4 only, no builds in the API, no Docker socket outside the worker, no secrets in logs or image layers,
no destructive cleanup without a dependency check.

## Progress

| Phase | Branch | Status |
|---|---|---|
| 0 Architecture | `phase/0-architecture` | done |
| 1 Foundation: auth, setup, settings, compose, install | `phase/1-foundation` | done |
| 2 Projects, environments, apps, variables, container deploys | `phase/2-projects-apps` | done |
| 3 Shared Postgres / Redis / RabbitMQ | `phase/3-shared-infrastructure` | done |
| 4 GitHub App, webhooks | `phase/4-github` | done (not yet tried against a real GitHub App) |
| 5 Build engine, rollback | `phase/5-build-engine` | done |
| 6 Traefik routing, domains, TLS, Cloudflare | `phase/6-networking` | done (Let's Encrypt and Cloudflare not yet tried for real) |
| 7 Observability | `phase/7-observability` | done |
| 8 PR previews, monorepos, Checks API | `phase/8-advanced-github` | done (previews and checks not yet tried against real GitHub) |
| 9 Backups, upgrade, audit, notifications, cleanup | `phase/9-operations` | done (`install.sh` and `upgrade.sh` not yet run on a clean server) |
| 10 Advanced capabilities | none | deferred until there is real usage |
| 11 Clean architecture, CQRS in every backend module | `phase/11-clean-architecture` | done (upgrade of a live server not yet tried) |
| 12 Observability stack in this repository | `phase/12-observability-in-repo` | done (upgrade of a server with existing data not yet tried) |
| 13 Projects from an `autodeploy.yaml` | `phase/13-blueprint` | done (not yet tried against real GitHub) |
| 14 Apply a changed `autodeploy.yaml` | `phase/14-apply-blueprint` | done (not yet tried against real GitHub) |
| 15 Monitoring page with own dashboard editor | `phase/15-dashboards` | done (tried against real Prometheus and Loki with generated data, not on a server) |
| 16 Errors in the panel, with an own receiver for Sentry SDKs | `phase/16-errors` | done (tried with the Python, Node and browser SDKs through Traefik, not on a server) |
| 17 Alert rules and channels in the panel; Grafana is optional | `phase/17-alerts` | done (rules tried against real Prometheus and Loki with generated data; not on a server, nor with real Slack or Telegram) |
| 18 Grafana and GlitchTip removed; friendlier scripts | `phase/18-remove-grafana` | done (install, upgrade, backup, restore and uninstall ran as root in an Ubuntu container against a real Docker; not on a server, and installing Docker itself was not tried) |
| 19 Dashboards and alerts in `autodeploy.yaml` | `phase/19-monitoring-in-yaml` | done (not yet tried against real GitHub) |
| 20 API tokens and MCP server | `phase/20-api-tokens-mcp` | done (tried with Claude Code against the production image; not on a server or behind HTTPS) |
| 21 Import and export: Grafana, Prometheus rules, Docker Compose | `phase/21-import-export` | done |
| 22 Backups copied to an S3 bucket | `phase/22-s3-backups` | done (tried against a real S3 server, not against AWS or another provider) |
| 23 Scheduled jobs | `phase/23-scheduled-jobs` | done |
| 24 MySQL and MongoDB | `phase/24-more-databases` | done |
| 25 Copy the data of a database from another server | `phase/25-copy-data` | done (from the same database versions and MariaDB; not from a managed provider) |
| 26 Predefined applications from official images | `phase/26-catalog` | done (each of the 17 was installed once and deployed again) |
| 27 Permissions for each project | `phase/27-permissions` | done (dashboards belong to a project by their name) |
| 28 Documentation site | `phase/28-docs-site` | done (never published yet) |
| 29 Frontend review against the Nuxt UI skill | `phase/29-frontend-review` | done (all pages, light and dark, desktop and phone) |

## What changed from the original plan, and why

Problems fixed:

1. **First-run hijack.** An open admin setup screen belongs to whoever reaches the port first.
   Setup now needs a one-time token printed by `install.sh`.
2. **`PUSHING` state had no meaning.** One server has no registry; images stay in the local engine.
   State removed. `SUPERSEDED` added, because the original had no state for a replaced deployment.
3. **Telemetry broke environment isolation.** The observability repo expected every app to join one
   shared `observability` network, where Loki and Prometheus have no authentication. Alloy joins each
   environment's network instead (see [observability.md](observability.md)).
4. **Compose apps are a host takeover.** An untrusted compose file can mount `/` or the Docker
   socket. Deferred to phase 10; multi-container systems are several apps in one environment.
5. **Fork pull requests.** Building one with real secrets leaks them. Previews are only built for
   branches of the same repository.
6. **Rollback ignored variables.** Each deployment keeps an encrypted snapshot of its user
   variables. Resource credentials are always resolved live, so rotation does not break rollback.
7. **Traefik's Docker provider needs the Docker socket.** Traefik reads files written by the worker.

Simplified:

| Original | Now | Reason |
|---|---|---|
| Celery + platform Redis + scheduler | Postgres job table, one worker process | jobs survive restarts, cancellation and per-app locking are plain SQL, two fewer processes |
| Web container (Nuxt server) | static SPA served by the API | one fewer container and no Node at runtime |
| Four layers in every module | adopted in phase 11 as `core / infrastructure / presentation`, with one shared unit of work | see ADR-3 |
| `packages/*` | none | nothing is shared between two deployables |
| Pinia, TanStack Query | Nuxt built-ins (`useState`, `useFetch`) | nothing left for them to do |
| Remote-server abstraction | one `DockerEngine` class | the class is the seam; no second implementation yet |

Deferred (phase 10): compose apps, buildpacks, alerts by e-mail, Cloudflare Tunnel. Never: several servers. This is for
one server with many applications, such as a development server.

## Phases

Each phase ends with passing tests and an `--no-ff` merge into `main`.

1. **Foundation** - FastAPI app, Alembic, argon2 passwords, DB sessions, setup token, users and roles,
   settings, job queue and worker, health, Nuxt shell, compose file, `install.sh`.
2. **Projects and apps** - CRUD, encrypted variables with bulk `.env` import, Docker adapter,
   deployment state machine for prebuilt images, health checks, start/stop/restart, live log stream.
3. **Shared infrastructure** - providers for Postgres (role + database), Redis (ACL user + key prefix),
   RabbitMQ (vhost + user); links inject variables; rotation; delete blocked while linked.
4. **GitHub** - App manifest flow, installation tokens, repositories, branches, commits, signed and
   idempotent webhooks, auto-deploy on push, deployment statuses.
5. **Build engine** - isolated BuildKit builder with limits, Dockerfile and static strategies, build
   args and build secrets, timeouts, cancellation, rollback, image retention.
6. **Networking** - Traefik file routes, generated and custom domains, DNS check, HTTPS, Cloudflare DNS.
7. **Observability** - Alloy extension, OTel variables, deployment labels, logs/metrics/traces UI.
8. **Advanced GitHub** - PR previews with own resources and expiry, watch paths, Checks API.
9. **Operations** - backup/restore with key, schedule and retention, upgrade, audit log, events,
   disk/health/certificate alerts, cleanup.

### Phase 20: API tokens and MCP server

1. **Tokens** belong to `identity`: table `api_tokens` with name, SHA-256 of the token, owner, read-only flag, optional
   expiry and last use. Shown once, `ad_` in front so that secret scanners can find it. A token acts as its owner with the
   owner's current role; deleting the user deletes it.
2. **API access**: `Authorization: Bearer ad_...` works on every `/api/v1` endpoint that accepted a session, in the one place
   that decides who is calling (`identity/presentation/security.py`). A read-only token cannot use POST, PUT, PATCH or
   DELETE. Tokens, passwords, sign-out and changes to users need a browser session, so a leaked token
   cannot make access that outlives it.
   The audit log names the token. `GET /deployments/{id}/logs` returns log lines without a stream.
3. **MCP** at `/mcp` (streamable HTTP, stateless) with FastMCP. The tools are generated from the OpenAPI schema and call
   the API inside the process with the caller's token, so permissions, validation and audit exist once.
   Left out: accounts, settings, backups, GitHub App setup, and revealing credentials, which would end up in a chat.
4. **Panel**: tokens on the Account page, with the addresses for the API and MCP.
5. Tests, and [integrations.md](integrations.md).

Not in this phase: OAuth for MCP (clients that cannot send a header, such as claude.ai connectors), permissions per project,
tokens without a user, rate limits.

### Phase 21: import and export

Moving here from another platform, and away again. Converters only translate text: they save nothing, and say what they
could not translate. What they produce goes through the same endpoints and checks as everything else.

1. **Monitoring, in**: Grafana dashboards (JSON, also several files), Grafana alert rules (YAML or JSON export), Prometheus and
   Loki rule files, and the `dashboards` and `alerts` of an `autodeploy.yaml`. The kind of file is recognised. The panel shows
   the result and saves it, or gives the `autodeploy.yaml` for it.
2. **Monitoring, out**: a dashboard as Grafana JSON or `autodeploy.yaml`; alert rules as Grafana, Prometheus or `autodeploy.yaml`.
3. **Applications, in**: `docker-compose.yml` to `autodeploy.yaml`. Databases become services, URLs to them become links.
   Values that look secret are never written into the file, only their names.
4. **Applications, out**: an environment as `autodeploy.yaml` or as `docker-compose.yml`, without the values of secrets.
5. Tests, also with the Grafana files of the old observability repository, and [migration.md](migration.md).

Not in this phase: formats of one platform only (Heroku, Render, Railway), Kubernetes, and copying the data of databases.

### Phases 22 to 27

22. **Backups to S3**: after each backup a job copies what the bucket lacks. The manifest goes last, so an interrupted copy
    does not count. Own retention; a marker keeps two servers out of the same folder. A copy can be fetched and restored.
23. **Scheduled jobs**: a command of an application on a cron schedule, in a new container of the deployed image with the
    same variables, volumes and network. History with output, an alert when it fails, also in `autodeploy.yaml`.
24. **MySQL and MongoDB**: two more providers, each its own Compose profile, because they need a lot of memory. Part of
    backups and restores, `autodeploy.yaml` and the Compose converter.
25. **Copy data**: the address of a database elsewhere fills a Postgres, MySQL or MongoDB resource.
26. **Catalog**: applications such as Grafana or pgAdmin from official images, with their volumes, secrets and
    databases, created and deployed in one step.
27. **Permissions**: members see only projects they were added to, as a viewer or an editor. Administrators see all.

## Acceptance scenario

Install, create admin, connect GitHub, deploy a FastAPI repo with Postgres, Redis and a Celery
worker, check health, credentials, logs, metrics and traces, push a commit, see the redeploy, roll back.
