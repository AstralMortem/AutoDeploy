# Observability

Logs, metrics, traces and profiles of every application, without changes to the application's settings. The
stack is in [`observability/`](../observability) and runs as its own compose project, `autodeploy-observability`,
so the platform keeps working when it does not. It came from the repository `AstralMortem-Org/observability`
(commit `4854c51`), which AutoDeploy no longer needs.

## What runs

| Service | Role | Kept for |
|---|---|---|
| Alloy | the only collector: container logs, `/metrics`, cAdvisor, OTLP, profiles | |
| Loki | logs | 3 days |
| Prometheus | metrics | 24 days or 4 GB |
| Tempo | traces, and metrics made from them | 7 days |
| Pyroscope | CPU profiles | 7 days |
| node-exporter | disk, CPU and memory of the server | |
| Grafana | dashboards and alert rules | |
| GlitchTip (optional) | errors, for those who want more than [the panel's own](#errors) | |
| Telegram bot (optional) | Grafana and GlitchTip alerts in a chat, status on request | |

```mermaid
flowchart LR
  subgraph env["ad-env-&lt;id&gt;"]
    A[app container<br/>autodeploy.* labels]
  end
  A -->|OTLP, alloy:4317| AL[Alloy]
  A -.->|stdout| AL
  AL -.->|scrape /metrics| A
  AL --> L[Loki] & P[Prometheus] & T[Tempo] & Y[Pyroscope]
  API[api] --> L & P & T
  G[Grafana] --> L & P & T & Y
```

## Turn it on

A new installation with PROFILE `standard` starts it when the server has about 4 GB of memory; `full` always
does, with GlitchTip. An upgrade never adds it to a server that ran without it.

Everything is set in `platform.env`. After an edit run `sudo ./scripts/install.sh` again.

| Setting | Meaning |
|---|---|
| `OBSERVABILITY` | `true` or `false`. Turning it off does not stop it: run `scripts/observability.sh down` |
| `GRAFANA` | `false` stops Grafana and frees its memory; its data stays. [Dashboards](#dashboards-in-the-panel) and [alerts](#alerts) in the panel work without it |
| `GRAFANA_DOMAIN` | public hostname, for example `grafana.example.com`. Point its DNS at the server; Traefik adds HTTPS |
| `GRAFANA_ADMIN_PASSWORD` | generated; the user is `admin`. Only read on the first start |
| `COMPOSE_PROFILES` | add `,glitchtip` for GlitchTip. [Errors in the panel](#errors) work without it |
| `GLITCHTIP_HOST` | public hostname of GlitchTip. Without it applications cannot reach it |
| `GLITCHTIP_ADMIN_EMAIL`, `GLITCHTIP_ADMIN_PASSWORD` | its only account, created on the first start |
| `GLITCHTIP_EMAIL_URL`, `GLITCHTIP_FROM_EMAIL` | for alerts by e-mail |
| `TELEGRAM_BOT_TOKEN` | from @BotFather. Setting it starts the bot |
| `TELEGRAM_CHAT_ID`, `TELEGRAM_ALLOWED_USER_IDS` | send `/start` to the bot: it answers with both ids |
| `PROMETHEUS_RETENTION`, `PROMETHEUS_RETENTION_SIZE`, `PYROSCOPE_RETENTION` | Loki and Tempo have theirs in their own files |
| `<SERVICE>_MEMORY_LIMIT`, `<SERVICE>_GOMEMLIMIT` | see `observability/docker-compose.yml` |

Without a domain Grafana is on `127.0.0.1:3003` and GlitchTip on `127.0.0.1:3004` of the server:
`ssh -L 3003:127.0.0.1:3003 <server>`.

Applications deployed before the stack was added get their `OTEL_*` variables with their next deployment.

[Alerts of the panel](#alerts) need none of the following. To get alerts from Grafana in Telegram, choose the contact point `telegram` once in Grafana under **Alerting > Notification
policies**. In GlitchTip, add the webhook `http://telegram-bot:8080/glitchtip` to a project's alerts.

## Dashboards in the panel

**Monitoring** shows dashboards without Grafana. Four come with AutoDeploy: Applications, Containers, Logs and
Monitoring stack. They cannot be changed, because an upgrade may replace them; **Duplicate** makes a copy that can.

Everybody who can sign in sees every dashboard, so also the logs of every project. Only administrators can edit:
other users run saved queries only. Dashboards are in AutoDeploy's database, and so in its backups.

| Panel | Query |
|---|---|
| Line chart, current values, table | PromQL, or LogQL that counts lines. A table has one column per query |
| Log lines | one LogQL query; the newest 1000 lines |
| Text | none |

- **Variables** are filters above the dashboard. Use them as a regular expression: `up{env=~"$env"}`. Nothing chosen
  matches everything. Loki needs one filter that cannot be empty: `{service=~".+", env=~"$env"}`.
- `$__rate_interval` is a window that fits the time range: `rate(http_requests_total[$__rate_interval])`.
  `$__range` is the whole range.
- **Name** is the text in the legend; `{{service}}` puts in a label.

A chart shows at most 30 lines and a table 500 rows. The four dashboards are in
`apps/api/autodeploy/observability/infrastructure/built_in.json`.

## Alerts

**Alerts** shows what is wrong now, the rules, and for administrators the configuration.

**Rules** need the observability stack. The worker runs each query every minute and compares every series with the
limit; each series is an alert of its own, at most 20 of one rule. A series over the limit is *pending* until the
minutes of the rule have passed. No data is no alert. When Prometheus or Loki does not answer for 5 minutes, alerts
stay as they are and that is reported itself.

Twelve rules are there from the start. They are ordinary rules: change, turn off or delete them. An upgrade does not
bring them back.

**Configuration** applies to every alert, also those that need no stack: a full disk, crashing applications,
unhealthy services, certificates, failed deployments and backups, new errors.

- **Channels** are webhooks (Slack, Discord, Mattermost, Google Chat) and Telegram bots. Each has a lowest level.
  URLs and tokens are stored encrypted and never shown again.
- **Pause all** holds messages back for some hours, for example during maintenance. Alerts that are still open then
  are sent. What ended meanwhile, and single events such as a failed deployment, are only in **Activity**.
- Messages can repeat while an alert is open, and tell when it is gone.

Grafana keeps its own rules. If you connected its contact point `telegram`, the same problem can now be reported
twice: disconnect that contact point, or set `GRAFANA=false`.

## What an application gets

| Signal | What to do |
|---|---|
| Logs, container CPU and memory | nothing. One JSON object per line with `level`, `trace_id` and `span_id` makes them filterable |
| Traces | use an OpenTelemetry SDK, for example start with `opentelemetry-instrument`. `OTEL_*` is set already |
| Metrics | serve Prometheus metrics and enter the port under **Settings > Metrics port** |
| Profiles | Pyroscope SDK with the address `http://alloy:4040` |
| Errors | use a Sentry SDK, started without a DSN: `SENTRY_DSN` is set already. See [Errors](#errors) |

`observability/examples/fastapi-demo` does the first three; deploy it from this repository with that build
context and metrics port 8000. The skill `configure-observability-logging` in `.claude/skills` applies the same to
an existing Python service, and `build-service-dashboard` makes a dashboard for it.

Labels are `service` (`<project>-<app>`), `env`, `project`, `app_id`, `container` and `level`. Anything with many
values, such as trace ids, is structured metadata. The deployment and commit are attributes of the traces.

## Errors

**Errors** in the panel, and the tab of the same name of an application, need no other service. AutoDeploy receives what
[Sentry SDKs](https://docs.sentry.io/platforms/) send, groups it and shows the stack trace, the request and what
happened before; with the observability stack also the logs of that minute.

- The next deployment sets `SENTRY_DSN`, `SENTRY_ENVIRONMENT` and `SENTRY_RELEASE` (the commit). An application with
  its own `SENTRY_DSN` variable gets none of them, and keeps sending to where it did.
- **Websites:** code in a browser needs the public DSN from the **Errors** tab. It exists once the panel has a domain.
  Whoever visits the website can read it, and can send errors with it.
- **Grouping:** the types of the exceptions and the functions of the application they went through, not line numbers.
  A `fingerprint` set in the SDK wins. Minified functions get new names with every build, so those errors start anew.
- A resolved error opens again when it happens again; an ignored one does not.
- Everybody who can sign in sees all errors and can resolve them. Values whose name looks like a password or token are
  removed, but messages and source lines are stored as they come.

Kept: 10 events of each error, 500 errors of each application, 30 days after they were last seen, 64 KB of each
event. At most 300 events a minute are accepted from one application. Only errors and messages are stored:
no transactions, sessions, replays, attachments or source maps. The trace is shown when the SDK uses the trace id of
OpenTelemetry.

GlitchTip stays available for those who use it: set its DSN as `SENTRY_DSN`.

## Isolation

- Loki, Prometheus and Tempo have no login, so applications never join `ad-observability`. The worker attaches
  Alloy to each environment's network instead.
- The Alloy UI listens only on the internal network. Applications reach nothing but the OTLP and profile ports.
- Known limit: those ports have no login, so an application can send telemetry under another one's name.
- Alloy runs privileged and with the Docker socket, because cAdvisor needs both.

## Change it

- **Grafana dashboards** (separate from those in the panel): export the JSON from Grafana into `observability/grafana/dashboards/shared/` or
  `apps/<name>/`. It loads within 30 seconds. An edit made only in Grafana is lost with the next change of the file.
- **Anything else** in `observability/`: `sudo ./scripts/observability.sh up` recreates the containers when a file changed.
- `make observability` checks every configuration with the images that run it.

## When something is missing

| Problem | Look at |
|---|---|
| Any signal | `docker logs obs-alloy`; dashboard **Monitoring stack** |
| No logs | does the application write to stdout? In Grafana: `{service="<project>-<app>"}` |
| No metrics | is the metrics port set, and does the application listen on `0.0.0.0`? In Grafana: `up{service="..."}` |
| No traces | deployed since the stack was added? Traces appear after about 30 seconds |
| Alloy UI | `docker run --rm --network ad-observability -p 127.0.0.1:12345:12345 alpine/socat TCP-LISTEN:12345,fork TCP:alloy-ui:12345` |
