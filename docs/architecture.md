# Architecture

How AutoDeploy is built. Why it is built like this is in [Decisions](adr.md), and what it does not want to be in [Scope](scope.md).

## Context

```mermaid
flowchart LR
  dev([Developer]) -->|browser| P[AutoDeploy on one Linux server]
  GH[GitHub] -->|webhooks| P
  P -->|clone, statuses, checks| GH
  P -.->|optional DNS| CF[Cloudflare]
  P -->|ACME| LE[Let's Encrypt]
  U([App users]) -->|HTTPS| P
```

## Containers

```mermaid
flowchart TB
  net([Internet]) --> T[Traefik<br/>:80 :443]
  T --> API[api<br/>FastAPI + static Nuxt SPA<br/>no Docker socket]
  API --> DB[(platform Postgres)]
  W[worker<br/>jobs, reconcile, schedules] --> DB
  W -->|only socket holder| D[[Docker Engine]]
  W -->|route files| T
  W --> BK[BuildKit container<br/>CPU / RAM limits]
  W --> S[(shared Postgres, Redis, RabbitMQ,<br/>MySQL, MongoDB)]
  T --> A1[app containers]
  A1 --> S
  AL[Alloy] --> OBS[Loki, Prometheus, Tempo, Pyroscope]
  A1 -->|OTLP| AL
  API -->|queries| OBS
```

`api` and `worker` are two commands of the same image.

## Networks

| Network | Members | Purpose |
|---|---|---|
| `ad-control` (internal) | platform Postgres, api, worker | metadata; never reachable from apps |
| `ad-edge` | Traefik, api, worker | panel routing |
| `ad-services` (internal) | shared Postgres, Redis, RabbitMQ, MySQL, MongoDB, worker | provisioning |
| `ad-env-<id>` | one environment's apps, plus Traefik, Alloy and the shared services | app traffic, isolated per environment |
| `ad-observability` | observability stack, api, worker | telemetry queries, alert rules |

Only Traefik publishes public ports. The worker re-attaches Traefik, Alloy and the shared services to
environment networks every 30 s, because recreating a compose container drops those attachments.
Docker's default address pools allow roughly 30 bridge networks; `install.sh` widens them on a fresh engine.

## Backend modules (`apps/api/autodeploy`)

| Module | Owns |
|---|---|
| `shared` | base classes, config, database, crypto, job queue, HTTP errors; knows no other module |
| `identity` | users, sessions, API tokens, setup, settings |
| `projects` | projects, environments, applications, variables |
| `resources` | databases, cache spaces and queues, and their links to applications |
| `runtime` | Docker engine, containers, server status |
| `deployments` | state machine, builds, logs, rollback |
| `networking` | domains, Traefik files, Cloudflare |
| `github` | App, installations, webhooks, previews |
| `observability` | Loki / Prometheus / Tempo queries, dashboards, errors from Sentry SDKs, alert rules |
| `operations` | backups, audit, events, alert channels, cleanup |

Every module has the same three folders:

```text
<module>/
  core/
    domain/          entities, value objects, settings documents, repository protocols
    application/     commands, queries, one handler for each, ports.py (what the handlers need)
  infrastructure/    SQLAlchemy models and repositories, clients of Docker, GitHub, Traefik, ...
  presentation/      endpoints.py and schemas.py (HTTP), jobs.py (worker), providers.py (wiring)
```

A request goes `endpoint -> provider -> handler -> repository`, a job the same way from `jobs.py`.
Commands change state and commit once at the end; queries return DTOs and never commit. Logic that
several handlers share inside one transaction is in `core/application/services.py`, and never commits.

`unit_of_work.py`, `main.py`, `mcp.py` and `worker.py` in the package root put the modules together. `core` imports
no framework, no module imports another one's `infrastructure`, and the API cannot reach the Docker
client. `make boundaries` checks this (contracts in `apps/api/pyproject.toml`).

To add a use case: a command or query, its handler, a provider, an endpoint or job. A new error code
needs an HTTP status in `presentation/errors.py`; without one the API does not start.

## Data model

```mermaid
erDiagram
  USER ||--o{ SESSION : has
  USER ||--o{ API_TOKEN : has
  PROJECT ||--o{ ENVIRONMENT : has
  ENVIRONMENT ||--o{ APPLICATION : has
  ENVIRONMENT ||--o{ RESOURCE : has
  APPLICATION ||--o{ VARIABLE : has
  APPLICATION ||--o{ DOMAIN : has
  APPLICATION ||--o{ DEPLOYMENT : has
  APPLICATION ||--o{ RESOURCE_LINK : uses
  RESOURCE ||--o{ RESOURCE_LINK : "used by"
  DEPLOYMENT ||--o{ DEPLOYMENT_LOG : writes
  APPLICATION ||--o{ ISSUE : reports
  ISSUE ||--o{ ISSUE_EVENT : "newest of"
  SETTING { string key PK }
  JOB { string status }
  GITHUB_INSTALLATION { bigint id PK }
  GITHUB_EVENT { string delivery_id PK }
  AUDIT_ENTRY { string path }
  EVENT { string key }
```

- Deleting a project, environment or app cascades to its rows; the API refuses while containers or
  resources still exist, so cleanup always goes through a worker job first.
- `resource_link -> resource` is `RESTRICT`: a database in use cannot be deleted.
- Every variable value is encrypted. Source, build and runtime settings are columns on
  `application`: always read together, one row per app.

## Deployment lifecycle

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> cloning : git source
  queued --> deploying : prebuilt image or rollback
  cloning --> building
  building --> deploying
  deploying --> health_check
  health_check --> active
  active --> superseded : newer deployment active
  active --> rolled_back : replaced by a rollback
  queued --> cancelled
  cloning --> cancelled
  building --> cancelled
  deploying --> cancelled
  health_check --> cancelled
  cloning --> failed
  building --> failed
  deploying --> failed
  health_check --> failed
  active --> [*]
```

- `rolling`: start the new container, wait for health, switch the route, stop the old one. If health
  fails, the old container never stopped serving.
- `recreate`: required with volumes. Stop the old container, start the new one; if it fails, the old
  one is started again. This has downtime.

Zero downtime is only promised for `rolling` with an HTTP health check.

## Sequences

```mermaid
sequenceDiagram
  participant G as GitHub
  participant A as api
  participant D as Postgres
  participant W as worker
  G->>A: push webhook
  A->>A: verify HMAC
  A->>D: insert delivery id (unique) + job
  A-->>G: 202
  W->>D: claim job (SKIP LOCKED)
  W->>D: create deployment per matching app
  W->>G: deployment status in_progress
  W->>W: clone, build, start, health check
  W->>D: active, logs
  W->>G: deployment status success
```

```mermaid
sequenceDiagram
  participant U as User
  participant A as api
  participant W as worker
  participant P as shared Postgres
  U->>A: add Postgres to environment
  A->>W: job resource.provision
  W->>P: CREATE ROLE / DATABASE, REVOKE CONNECT FROM PUBLIC
  W->>A: resource ready, credentials encrypted
  U->>A: link resource to app
  Note over W: next deployment injects DATABASE_URL
```

## API

`/api/v1`: `setup`, `auth`, `users`, `tokens`, `settings`, `projects`, `environments`, `applications`,
`deployments`, `resources`, `domains`, `github`, `infrastructure`, `observability`, `dashboards`, `errors`, `backups`,
`events`, `audit`, `catalog`, `alerts`. The OpenAPI schema, `/api/openapi.json`, needs a session or an API token. `/api/docs` is a public page
without any content of its own: it loads the schema with the visitor's session or token. Descriptions come from the docstrings and
`Field(description=...)` in the code, common errors from `shared/presentation/http/openapi.py`. Live logs use SSE with
`Last-Event-ID`; state is in Postgres, so any API process can resume a stream. `POST /api/<number>/envelope/`
receives errors from Sentry SDKs; its key is the only login, and applications reach it as `http://ad-traefik`.

Every endpoint takes the session cookie or an API token (`Authorization: Bearer`); `current_user` in
`identity/presentation/security.py` decides. What needs `current_session` is for browsers only. `/mcp` offers the same API
to AI assistants (`autodeploy/mcp.py`). See [API](api.md) and [MCP server](mcp.md).

## Frontend (`apps/web`)

Nuxt 4 in SPA mode with Nuxt UI v4. Pages: overview, projects, application (deployments, variables,
domains, resources, logs, metrics, traces, settings), deployments, infrastructure, GitHub, settings.

## Install, upgrade, recovery

How to do it: [Run a server](operations.md), [Backups](backups.md), [Upgrade](upgrades.md).

- `install.sh` is idempotent: it creates missing files and never rewrites an existing `platform.env`.
- `upgrade.sh`: backup, fetch, build, migrate, restart. Migrations are forward-only; recovery is a restore.
- A backup holds the platform database, app databases, volumes and `platform.env`, which contains the
  encryption key. Without the key the secrets in the database are unreadable.

## Profiles

| Profile | Runs | Planned minimum |
|---|---|---|
| minimal | Traefik, platform Postgres, api, worker | 1 vCPU, 1 GB |
| standard | + shared Postgres / Redis / RabbitMQ, observability from about 4 GB of memory | 2 vCPU, 4 GB |
| full | the same, with observability whatever the memory | 2 vCPU, 4 GB |

Minimums are estimates until measured; app and build memory comes on top.
