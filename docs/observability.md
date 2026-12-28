# Observability

Logs, metrics, traces and profiles of every application, without changes to the application's settings. The
stack is in [`observability/`](https://github.com/AstralMortem/AutoDeploy/tree/main/observability) and runs as its own compose project, `autodeploy-observability`,
so the platform keeps working when it does not. It takes about 1.1 GB of memory and is optional.

What you see of it in the panel: [Dashboards](dashboards.md), [alert rules](alerts.md#rules), and the **Logs**, **Metrics** and **Traces** tabs
of an application. [Errors](errors.md) work without it.

## What runs

| Service | Role | Kept for |
|---|---|---|
| Alloy | the only collector: container logs, `/metrics`, cAdvisor, OTLP, profiles | |
| Loki | logs | 3 days |
| Prometheus | metrics | 24 days or 4 GB |
| Tempo | traces, and metrics made from them | 7 days |
| Pyroscope | CPU profiles | 7 days |
| node-exporter | disk, CPU and memory of the server | |
| Telegram bot (optional) | answers with the status of the server in a chat; [alerts](alerts.md) do not need it | |

Dashboards, alert rules and errors are part of the panel itself.

```mermaid
flowchart LR
  subgraph env["ad-env-&lt;id&gt;"]
    A[app container<br/>autodeploy.* labels]
  end
  A -->|OTLP, alloy:4317| AL[Alloy]
  A -.->|stdout| AL
  AL -.->|scrape /metrics| A
  AL --> L[Loki] & P[Prometheus] & T[Tempo] & Y[Pyroscope]
  API[api, worker] --> L & P & T
```

## Turn it on

A new installation with PROFILE `standard` starts it when the server has about 4 GB of memory, or asks when there
is a terminal; `full` always does. An upgrade never adds it to a server that ran without it.

Everything is set in `platform.env`. After an edit run `sudo ./scripts/install.sh` again.

| Setting | Meaning |
|---|---|
| `OBSERVABILITY` | `true` or `false`. Turning it off does not stop it: run `scripts/observability.sh down` |
| `TELEGRAM_BOT_TOKEN` | from @BotFather. Setting it starts the bot |
| `TELEGRAM_ALLOWED_USER_IDS` | who may ask it, separated by commas. Send `/start` to the bot: it answers with your id |
| `PROMETHEUS_RETENTION`, `PROMETHEUS_RETENTION_SIZE`, `PYROSCOPE_RETENTION` | Loki and Tempo have theirs in their own files |
| `<SERVICE>_MEMORY_LIMIT`, `<SERVICE>_GOMEMLIMIT` | see [Configuration](configuration.md#observability) |

Applications deployed before the stack was added get their `OTEL_*` variables with their next deployment.

## What an application gets

| Signal | What to do |
|---|---|
| Logs, container CPU and memory | nothing. One JSON object per line with `level`, `trace_id` and `span_id` makes them filterable |
| Traces | use an OpenTelemetry SDK, for example start with `opentelemetry-instrument`. `OTEL_*` is set already |
| Metrics | serve Prometheus metrics and enter the port under **Settings > Metrics port** |
| Profiles | Pyroscope SDK with the address `http://alloy:4040`. [Look at them](#profiles) in Pyroscope itself |
| Errors | use a Sentry SDK, started without a DSN: `SENTRY_DSN` is set already. See [Errors](errors.md) |

`observability/examples/fastapi-demo` does the first three; deploy it from this repository with that build
context and metrics port 8000. The skill `configure-observability-logging` in `.claude/skills` applies the same to
an existing Python service.

Labels are `service` (`<project>-<app>`), `env`, `project`, `app_id`, `container` and `level`. Anything with many
values, such as trace ids, is structured metadata. The deployment and commit are attributes of the traces.

## Profiles

The panel does not show them. Pyroscope has pages of its own, but no login, so they are only on `127.0.0.1:4040` of
the server: `ssh -L 4040:127.0.0.1:4040 <server>`, then <http://localhost:4040>. `PYROSCOPE_PORT` changes the port.

## Isolation

- Loki, Prometheus and Tempo have no login, so applications never join `ad-observability`. The worker attaches
  Alloy to each environment's network instead.
- The Alloy UI listens only on the internal network. Applications reach nothing but the OTLP and profile ports.
- Known limit: those ports have no login, so an application can send telemetry under another one's name.
- Alloy runs privileged and with the Docker socket, because cAdvisor needs both.

## Change it

- After a change in `observability/`, `sudo ./scripts/observability.sh up` recreates the containers.
- `make observability` checks every configuration with the images that run it.

## When something is missing

| Problem | Look at |
|---|---|
| Any signal | `docker logs obs-alloy`; dashboard **Monitoring stack** |
| No logs | does the application write to stdout? In a panel of a dashboard: `{service="<project>-<app>"}` |
| No metrics | is the metrics port set, and does the application listen on `0.0.0.0`? In a panel of a dashboard: `up{service="..."}` |
| No traces | deployed since the stack was added? Traces appear after about 30 seconds |
| Alloy UI | `docker run --rm --network ad-observability -p 127.0.0.1:12345:12345 alpine/socat TCP-LISTEN:12345,fork TCP:alloy-ui:12345` |
