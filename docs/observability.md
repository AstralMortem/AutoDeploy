# Observability integration

Source of truth: `AstralMortem-Org/observability`, inspected at commit `4854c51`.

## What the repository provides

- Alloy `v1.19.2` is the only collector: OTLP on 4317/4318, Docker logs, `/metrics` scraping, cAdvisor.
- Loki `3.7.8`, Prometheus `v3.14.0`, Tempo `2.10.8` (span and service-graph metrics), Pyroscope `2.5.1`,
  node_exporter `v1.9.1`, Grafana `13.2.2` with provisioned datasources, shared dashboards and alerts.
- GlitchTip `7.0.0` for errors, and a Telegram bot that relays alerts.
- One compose file, `.build/docker-compose.yml`, run with `--project-directory <repo root>`, on an external
  network named `observability`.

## Constraints found

| Finding | Consequence here |
|---|---|
| Repository is private | the installer needs a local path or a deploy key (`OBSERVABILITY_SRC`) |
| Containers have fixed `obs-*` names | one stack per host; the installer stops if a foreign one exists |
| GlitchTip and Telegram secrets are required to parse the file, even when unused | installer generates or stubs them |
| Metrics are scraped only on networks named `observability` or `coolify` | our Alloy file scrapes `ad-env-*` |
| Loki, Prometheus, Tempo have no auth | apps never join `observability`; Alloy joins their network |
| Default URLs point at the owner's domains | installer always sets `GRAFANA_ROOT_URL` and `GLITCHTIP_DOMAIN` |
| README says 7-day Loki retention, `loki.yaml` says 72 h | the UI states 3 days for logs |

## Integration

```mermaid
flowchart LR
  subgraph env["ad-env-&lt;id&gt;"]
    A[app container<br/>autodeploy.* labels]
  end
  AL[Alloy: config.alloy + autodeploy.alloy]
  A -->|OTLP alloy:4317| AL
  A -.->|stdout| AL
  AL -.->|scrape /metrics| A
  AL --> L[Loki] & P[Prometheus] & T[Tempo]
  API[api] --> L & P & T
```

1. A compose override makes Alloy load a directory: the repo's `config.alloy` plus our `autodeploy.alloy`,
   which forwards into the pipelines the repo already defines. No second collector or backend.
2. App containers carry `autodeploy.*` labels and not `observability.enable`, so nothing is collected twice.
3. Labels: `service`, `env` (existing dashboards keep working), `project`, `app_id`, `container`.
   Deployment id and commit are structured metadata in Loki, resource attributes in traces and part of the
   container name, to keep label cardinality low.
4. Every app gets `OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_RESOURCE_ATTRIBUTES`. Apps that
   use an OTel SDK need nothing else; others still get logs and container metrics.

| Profile | Services started |
|---|---|
| minimal | none; logs come from Docker through the worker |
| standard | grafana, alloy, node-exporter and what they depend on |
| full | everything |
