# Architecture decisions

Each entry: problem, alternatives, decision, trade-off and what it means for operations.

## 1. Job execution: a Postgres table
Builds and deployments must survive restarts, be cancellable and never overlap for one app.
*Alternatives:* Celery + Redis (extra broker, results and cancellation still need our own state), arq.
**Decision:** a `jobs` table claimed with `FOR UPDATE SKIP LOCKED`, one asyncio worker holding an advisory lock.
*Trade-off:* one worker per installation and about one small query per second.
*Operations:* a restarted worker requeues whatever it was running; handlers are idempotent.

## 2. Two Postgres servers
*Alternatives:* one cluster for the platform and the apps.
**Decision:** separate instances. An app exhausting connections or disk must not take down the control
plane, and apps get no network path to platform metadata.
*Trade-off:* roughly 40 MB more idle memory.

## 3. Every module is split into core, infrastructure and presentation
*Alternatives:* `models / service / router / jobs` with the SQLAlchemy session as repository and unit of
work. The first versions were built that way.
**Decision:** a modular monolith with commands, queries and handlers (CQRS on one database), repositories
behind protocols, and import rules checked by a tool. See
[architecture.md](architecture.md#backend-modules-appsapiautodeploy).
Chosen simplifications:

- One `SAUnitOfWork` for all modules. Deploying, previews and backups change several modules in one
  transaction; each module still declares only the repositories it needs.
- No event bus: modules call each other's `core/application/services.py` in the same transaction.
- Long work (deployments, backups) uses several short transactions, never one open for minutes.

*Trade-off:* several files per use case, and explicit mapping between rows and entities. An entity read in
one transaction must be read again before it is updated in another.
*Operations:* nothing changed: same database, API, environment variables and commands.

## 4. Only the worker holds the Docker socket
**Decision:** the internet-facing API enqueues jobs and reads state from Postgres.
*Trade-off:* the UI sees container state up to 15 s late; container logs in the minimal profile go through a job.
*Operations:* socket access equals root on the host, so the worker exposes no port.

## 5. Traefik with file configuration
*Alternatives:* Docker provider (second socket holder), Caddy admin API, host nginx + certbot.
**Decision:** the worker writes one file per app into a watched volume.
*Trade-off:* routes are ours to clean up; the reconcile loop does it. Routing survives API and worker outages.

## 6. Builds in a dedicated BuildKit container
*Alternatives:* the engine's built-in BuildKit (no CPU/RAM limits), rootless BuildKit (needs host tuning).
**Decision:** a `docker-container` buildx builder with memory and CPU limits, on no platform network.
*Trade-off:* this container is privileged. It is the one documented exception, and untrusted `RUN`
steps execute inside its nested, unprivileged sandboxes.

## 7. Networks per environment, not per app
**Decision:** apps in one environment reach each other by name; environments cannot. See
[architecture.md](architecture.md#networks).
*Trade-off:* Docker's address pool limits the number of environments.

## 8. No registry
**Decision:** images stay in the local engine; the last five per app are kept for rollback.
*Trade-off:* applications cannot run on other servers, which is [out of scope](scope.md) anyway.

## 9. SPA served by the API
**Decision:** `nuxt generate` output is copied into the API image. Same origin, so no CORS and strict cookies.

## 10. Server-side sessions
*Alternatives:* JWT. **Decision:** random token in an HttpOnly cookie, SHA-256 of it in Postgres.
Revocation is a delete. CSRF: `SameSite=Lax` plus an `Origin` check on every unsafe method.

## 11. The observability stack is part of this repository
*Alternatives:* reference a checkout of the separate observability repository plus an override, as earlier versions did.
**Decision:** its files are copied to `observability/` and fitted to AutoDeploy; the separate repository is not used
any more. Two repositories had to be cloned and changed together, and most of the other one served setups this
platform replaces: Coolify, a host nginx, agents on other servers.
*Trade-off:* changes made in the old repository do not arrive here.
*Operations:* still its own compose project, with the same volume names, so existing data stays. See
[observability.md](observability.md).

## 12. RabbitMQ for queues
**Decision:** vhosts and users give real isolation and Celery supports it natively.
*Trade-off:* the heaviest shared service (about 150 MB); Redis covers small Celery setups.

## 13. Own receiver for errors
*Alternatives:* GlitchTip behind its API; a frame of its pages.
**Decision:** the API speaks the documented protocol of Sentry SDKs, and keeps errors in the platform's Postgres. GlitchTip
needs about 270 MB and its own accounts, tokens and projects, which would have to be kept equal to ours.
Applications send through Traefik, which is in their network already and passes on that one path only.
The DSN is derived from the application's id and the secret key, so there is nothing to create or store.
*Trade-off:* grouping, limits and cleanup are ours to maintain, there are no source maps, and one application's key cannot
be replaced on its own.

## 14. MCP tools are generated from the API
*Alternatives:* tools written by hand over the command and query handlers; a separate MCP container.
**Decision:** FastMCP turns the OpenAPI schema into tools, in the API process. Each call is a request to our own API with
the caller's token, so there is one place for permissions, validation and audit, and a new endpoint is a tool at once if its
tag is in `TAGS` in `autodeploy/mcp.py`.
*Trade-off:* 74 tools, described by endpoint names and docstrings; about 55 MB of memory in the API.
*Operations:* names of endpoint functions are now public: renaming one renames its tool and OpenAPI operation.

## 15. Setup needs a token
An open setup page belongs to whoever reaches the port first.
**Decision:** the installer prints a one-time token, and only its owner can create the first administrator.

## 16. The observability stack joins the environments, not the other way round
*Alternatives:* one shared network for telemetry that every application joins.
**Decision:** Alloy is attached to the network of each environment. Loki, Prometheus and Tempo have no login, and a shared network
would connect all environments with each other.
*Trade-off:* the worker has to attach it again whenever a container is recreated.

## 17. No Docker Compose applications
*Alternatives:* run a `docker-compose.yml` as it is.
**Decision:** a system of several containers is several applications in one environment. A Compose file can mount `/` or the Docker socket,
so running one from a repository would give that repository the server. Files are [converted](migration.md#applications) instead.

## 18. No previews for forks
**Decision:** only pull requests from branches of the same repository get a preview. Building a fork with real variables would give
them to a stranger.

## 19. Rollback uses old variables and current passwords
**Decision:** each deployment keeps an encrypted copy of its variables, so a rollback brings back what really ran. Passwords of shared
services are read at that moment, so replacing one does not break rollbacks.

## 20. Swagger UI from a CDN
*Alternatives:* put its files into the image.
**Decision:** `/api/docs` loads one fixed version from jsDelivr with a checksum (SRI), so a changed file is refused.
*Trade-off:* the page needs internet access in the browser. About 1.5 MB of files less to ship and update.

## 21. Railpack for repositories without a Dockerfile
*Alternatives:* Cloud Native Buildpacks (need the Docker socket or a registry), Nixpacks (no longer developed), own templates.
**Decision:** both steps of Railpack, planning and building, run in the BuildKit container of decision 6. Planning reads files of the
repository with other tools, so it must not run in the worker, which holds the Docker socket. The version is fixed in `builder.py`.
*Trade-off:* its images come from `ghcr.io/railwayapp`, and the versions of languages from the internet at the first build.

## 22. Ready images only for releases
*Alternatives:* build on every server; follow a `latest` image.
**Decision:** a checkout that is exactly a version tag gets the images with that tag. Anything else is built from the source that is
there, so what runs always matches the checkout. Compose sees the same local image names either way.
*Trade-off:* whoever controls the GitHub repository controls the images, as was already so for the source.

## 23. The deploy button goes through a static page
*Alternatives:* a central service that knows every panel; a link for one panel only.
**Decision:** a page of the documentation asks for the address of the panel and keeps it in the browser. The link only fills in a form: an
administrator sees the repository and what it describes, and confirms. Such a repository is read without the token of the GitHub App,
so a link cannot reach private ones.
*Trade-off:* the button needs the published documentation.
