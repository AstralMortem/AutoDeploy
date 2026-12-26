---
name: build-service-dashboard
description: >-
  Generate a full-featured Grafana dashboard for a backend built from the
  monorepo-template (FastAPI api + Celery worker) and provision it in the shared
  AutoDeploy observability stack. Covers golden signals, HTTP per-handler traffic/latency/
  errors, event-loop lag, connection pools, container CPU/memory, outbound
  dependencies (Tempo span metrics), Celery tasks, Pyroscope profiles and Loki
  logs. Use when adding a new service's dashboard, or extending one with
  domain metrics. Triggers: "dashboard for <service>", "grafana dashboard",
  "add service dashboard", "monitor new backend".
---

# Build a Grafana dashboard for a template-based backend

`templates/service-dashboard.json` is a ready dashboard wired to the exact
metric/label names the monorepo-template backend emits. You fill four
placeholders, drop the file into `observability/grafana/dashboards/apps/<name>/`,
and Grafana's file provider picks it up within 30 s (folder = `apps/<name>`).

## 1. Collect the values

`service` is always `<project>-<app>`, from the names in AutoDeploy — don't guess:

| Placeholder | Source | Template default |
|---|---|---|
| `__API_SERVICE__` | project and application name of the API | `acme-api` |
| `__WORKER_SERVICE__` | project and application name of the worker | `acme-worker` |
| `__UID__` | short, unique, kebab-case; also the folder name | e.g. `acme-api` |
| `__TITLE__` | human title | e.g. `Acme API` |

Check the UID is free: `grep -rl '"uid": "<uid>"' observability/grafana/dashboards`.

## 2. Render

```bash
D=observability/grafana/dashboards/apps/acme-api
mkdir -p "$D"
sed -e 's/__API_SERVICE__/acme-api/g' -e 's/__WORKER_SERVICE__/acme-worker/g' \
    -e 's/__UID__/acme-api/g' -e 's/__TITLE__/Acme API/g' \
    .claude/skills/build-service-dashboard/templates/service-dashboard.json > "$D/acme-api.json"
jq empty "$D/acme-api.json" && ! grep -n '__[A-Z_]*__' "$D/acme-api.json"   # valid JSON, no leftovers
```

## 3. What's in it

Variables: `env`, `handler`, `task`, `profile_service`, `search` (log regex).

| Row | Signals |
|---|---|
| Golden signals | req/s, 5xx ratio, p95/p99, event-loop lag, busiest pool %, task rate, task failure ratio |
| HTTP traffic | rate by handler, by status class, p50/95/99, p95 by handler, 4xx/5xx by handler, response size, top + slowest endpoints tables |
| Saturation | event-loop lag, pool usage % and in_use vs max (postgres, redis), container CPU/memory (cadvisor) |
| Outbound dependencies | span-metrics call rate, p95, errors per `span_name` (Postgres/Redis/HTTP/S3) |
| Celery tasks | rate, failure ratio, p95/p99, throughput/outcome/p95 by task, outcome table |
| Profiling | Pyroscope CPU time + flame graph (empty until `PYROSCOPE_SERVER_ADDRESS` is set) |
| Logs | volume by service×level, error logs, all logs with regex search |

Metric contract it relies on (from the template's
`shared/infrastructure/observability/`): `http_requests_total{handler,method,status}`
with grouped status (`2xx`/`5xx`), `http_request_duration_highr_seconds`,
`http_request_duration_seconds{handler}`, `http_response_size_bytes`,
`pool_connections{pool,state}`, `event_loop_lag_seconds` (gauge),
`celery_task_total{task,state}`, `celery_task_duration_seconds{task}`;
`service`/`env` labels are set by AutoDeploy. Span metrics
use `service` + `deployment_environment`. If the service renamed or dropped any
of these, fix the queries rather than leaving dead panels.

## 4. Extend with domain metrics

Add a row per domain concern **after** "Celery tasks" and before "Profiling";
shift `gridPos.y` of every panel below by the height you insert. Copy an
existing panel as the shape (stat h=4, timeseries/table h=8, 24 columns wide)
and keep panel `id`s unique. Rules the existing dashboards follow:

- Always filter `service="<svc>", env=~"$env"`; span metrics use `deployment_environment=~"$env"`.
- Rates use `[$__rate_interval]`; "selected range" tables use `[$__range]` + `instant: true`.
- Ratios divide by `clamp_min(..., 0.0001)`.
- Latency from histograms: `histogram_quantile(q, sum by (le[, dim]) (rate(..._bucket[...])))`.
- Datasource uids: `prometheus`, `loki`, `tempo`, `pyroscope`.
- Extra worker-only service (e.g. celery beat)? Add it to the Logs row selector `service=~"a|b|c"`.

Reference with a domain row:
`observability/grafana/dashboards/apps/atlas/atlas.json` (Mobile client API row; containers matched by service).

## 5. Verify

Without a running stack, parse-check all PromQL against a throwaway Prometheus:

```bash
docker run -d --rm --name prom-check -p 127.0.0.1:19090:9090 prom/prometheus:v3.14.0; sleep 4
jq -r '.panels[].targets[]? | select(.datasource.type=="prometheus") | .expr' "$D"/*.json \
 | sed -e 's/\$__rate_interval/5m/g; s/\$__range/1h/g; s/\$[a-z_]*/.*/g' \
 | while read -r e; do curl -s --get localhost:19090/api/v1/query --data-urlencode "query=$e" \
   | jq -e '.status=="success"' >/dev/null || echo "FAIL: $e"; done
docker stop prom-check
```

With the stack up, open the dashboard and confirm the `env` dropdown has
values — empty means the `service` label doesn't match (wrong placeholder or
no metrics port is set in the application's settings).

## Gotchas

- Container panels empty → wrong service name; Alloy turns the container's `autodeploy.service` label into `service`.
- Span-metric panels are scaled by `TRACE_SAMPLE_RATIO` and empty until the
  service exports traces.
- The template counts a failed task as `FAILURE` in both `task_postrun` and
  `task_failure`, so `celery_task_total{state="FAILURE"}` is ~2× real; the
  failure ratio here divides by `celery_task_duration_seconds_count` but still
  reads high until that's fixed in the service.
- Never edit the dashboard only in the Grafana UI — `allowUiUpdates` lets you,
  but the file wins on the next provision. Export JSON back into the repo.
