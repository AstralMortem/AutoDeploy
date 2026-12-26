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

## 3. Modules are `models / service / router / jobs`
*Alternatives:* four layers plus repositories and a unit of work in every module.
**Decision:** a modular monolith without per-module repositories; the SQLAlchemy session already is the
repository and the unit of work. External systems sit behind their own adapter classes.
*Trade-off:* services are tested against a real Postgres, not fakes.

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
*Trade-off:* remote servers (phase 10) will need one.

## 9. SPA served by the API
**Decision:** `nuxt generate` output is copied into the API image. Same origin, so no CORS and strict cookies.

## 10. Server-side sessions
*Alternatives:* JWT. **Decision:** random token in an HttpOnly cookie, SHA-256 of it in Postgres.
Revocation is a delete. CSRF: `SameSite=Lax` plus an `Origin` check on every unsafe method.

## 11. Observability is integrated by reference
**Decision:** run the existing repository's own compose file at a pinned commit, plus one Alloy file and
one compose override from here. Nothing is copied. See [observability.md](observability.md).

## 12. RabbitMQ for queues
**Decision:** vhosts and users give real isolation and Celery supports it natively.
*Trade-off:* the heaviest shared service (about 150 MB); Redis covers small Celery setups.
