---
name: configure-observability-logging
description: >-
  Wire a Python backend into the AutoDeploy observability stack (Alloy):
  structured JSON logging via structlog (with OpenTelemetry trace correlation),
  Prometheus metrics scraped from a /metrics endpoint, OTLP traces to Tempo,
  plus optional error tracking (sentry-sdk) and continuous
  profiling (Pyroscope). Use when setting up or fixing
  logging/metrics/tracing/errors/profiling in a FastAPI, Django,
  Flask, or plain-Python service that ships to this stack. Triggers: "configure
  logging", "set up structlog", "add prometheus metrics", "connect app to
  observability / Alloy", "JSON logs with trace ids", "add sentry", "add pyroscope / profiling".
---

# Configure observability logging for a Python backend

This skill makes any Python service emit signals the shared stack understands:

- **Logs** — structlog renders one JSON object per line to **stdout**; Alloy's
  Docker log source collects them. Each line carries the active `trace_id` /
  `span_id` so the panel links a log line to its trace.
- **Metrics** — a Prometheus `/metrics` endpoint (pull model). Alloy scrapes it
  once the metrics port is set in AutoDeploy.
- **Traces** — `opentelemetry-instrument` auto-instruments the framework and
  exports spans over OTLP to Alloy → Tempo.
- **Errors** (optional) — `sentry-sdk` sends exceptions to AutoDeploy,
  which groups them under **Errors**.
- **Profiles** (optional) — `pyroscope-io` pushes CPU profiles to Alloy
  (`:4040`) → Pyroscope.

The alert rules of the panel (5xx rate, p95 latency, error-log spike, target down,
container memory) apply to every wired service automatically — no per-app alert config needed, as long as the names below hold.

The reference implementation is `observability/examples/fastapi-demo/`. This
skill folder is **self-contained and portable** — copy it into any other repo's
`.claude/skills/` and it works there too.

## The invariant that ties it together

The JSON log keys **must** stay `timestamp`, `level`, `logger`, `message`,
`trace_id`, `span_id` — that is exactly what Alloy's `stage.json` extracts
(`level` → indexed label; `trace_id`/`span_id` → structured metadata for the
trace link). `templates/logging_config.py` already produces these. Don't rename
them. Log errors at `error`/`critical` — the "Error log spike" alert matches
`level=~"error|critical|fatal"`.

The HTTP alerts read `http_server_request_duration_seconds_*` (OTel semconv)
or `http_request_duration_highr_seconds_*` (prometheus-fastapi-instrumentator's
default). Keep one of them; don't rename metrics or turn off the default
histogram.

## Steps

1. **Add dependencies** (see `templates/requirements-snippet.txt`):
   `structlog`, `prometheus-fastapi-instrumentator` (FastAPI) or
   `prometheus-client` (other frameworks), plus the OpenTelemetry distro +
   framework instrumentation for traces.

2. **Copy `templates/logging_config.py`** into the app package. It configures
   structlog + routes stdlib logging (uvicorn/gunicorn/library logs) through the
   same JSON renderer. It is framework-agnostic.

3. **Call `configure_logging()` first thing at startup**, before any logger or
   the app object is created:
   ```python
   from app.logging_config import configure_logging
   configure_logging()               # or configure_logging("DEBUG")
   import structlog
   log = structlog.get_logger("my-service")
   ```
   Log with event + key/values: `log.info("user created", user_id=uid)`.

4. **Expose metrics.**
   - FastAPI:
     ```python
     from prometheus_fastapi_instrumentator import Instrumentator
     Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
     ```
   - Django: add `django-prometheus` (middleware + `/metrics` urlconf).
   - Flask / plain WSGI: `prometheus_client.make_wsgi_app()` mounted at `/metrics`.

5. **Launch under `opentelemetry-instrument`** for traces (Dockerfile CMD):
   ```dockerfile
   CMD ["opentelemetry-instrument", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
   ```

6. **Set the metrics port** in AutoDeploy: application > **Settings** > *Metrics port* (and path, if it is not
   `/metrics`). Nothing else: AutoDeploy sets the `OTEL_*` variables and the labels, and names the service
   `<project>-<app>`. Do not set `OTEL_SERVICE_NAME` yourself, or logs and traces stop matching.

7. **Errors → AutoDeploy (optional).** Copy `templates/monitoring.py` and call
   `configure_sentry()` right after `configure_logging()`. AutoDeploy sets
   `SENTRY_DSN` itself, and shows the errors under **Errors**. To use Sentry
   instead, add its DSN as the variable `SENTRY_DSN`. Unset DSN = disabled. Drop expected 4xx / validation errors in
   a `before_send` hook if they get noisy.

8. **Profiles → Pyroscope (optional).** Set
   `PYROSCOPE_SERVER_ADDRESS=http://alloy:4040` and call
   `configure_profiling("<service>")` **in each worker after fork** (gunicorn
   `post_fork`, Celery `worker_process_init`) — the sampler thread isn't
   inherited. Use `os.environ["OTEL_SERVICE_NAME"]`
   as the name.

## Verify

Run the service, hit an endpoint, and confirm all three:

```bash
curl -s localhost:8000/ >/dev/null
docker logs <container> | tail -1        # one JSON line with non-empty trace_id/span_id
curl -s localhost:8000/metrics | head    # Prometheus exposition text
```

Then in AutoDeploy: the application's logs, metrics and traces tabs, or a dashboard panel with
`{service="<name>"}` (Loki) or `up{service="<name>"}` (Prometheus); a log line links to its trace. If enabled: raise a test exception and check it lands
under Errors in AutoDeploy; profiles show under the service name in Pyroscope (`127.0.0.1:4040` of the server).

## Notes / pitfalls

- Metrics are **pulled**, not pushed — if `/metrics` returns data but nothing
  shows in Prometheus, the metrics port is not set, or the
  application was not deployed again after setting it.
- Empty `trace_id`/`span_id` on a line just means there was no active span
  (e.g. startup logs) — expected, the JSON shape stays stable.
- Listen on `0.0.0.0`, not `127.0.0.1`: Alloy scrapes over the environment's network.
- Don't put secrets in log fields or Sentry frame locals —
  `include_local_variables=False` is set for that reason.
- Keep `configure_logging()` the first call at import time; configuring after a
  library grabs a logger leaves that logger on the default handler.
