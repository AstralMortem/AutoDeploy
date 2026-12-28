# Moving from another platform

Everything here only translates text. Nothing is saved or deployed until you confirm, and the result comes with a list of what
could not be translated. Read that list: it is the work that is left.

| From | Take | Where |
|---|---|---|
| Coolify, Dokploy, Portainer, a plain server | `docker-compose.yml` | **New project > From Compose** |
| Grafana | dashboards as JSON, alert rules as YAML or JSON | **Monitoring > Import**, or **Alerts > Rules > Import** |
| Prometheus, Loki | alert rule files | the same |

## Applications

1. Convert the `docker-compose.yml`. Correct what the notes say.
2. Put the result into the root of the repository as [`autodeploy.yaml`](autodeploy-yaml.md).
3. Create the project with **From GitHub**. It asks for the secrets.
4. Copy the data, see below. Then point the DNS records to the new server.

What happens to the parts of the file:

| Compose | AutoDeploy |
|---|---|
| Postgres, MySQL, MariaDB, MongoDB, Redis, RabbitMQ and images based on them | a service. Extensions such as PostGIS are not there: check that you need none |
| A variable with a URL to one of them | a link, which sets the variable |
| `DB_HOST: db` and similar | left out. Read the whole address from `DATABASE_URL` instead |
| `PASSWORD: abc`, a URL with a password, `${NAME}` | a name under `secrets`. The value is never in the result |
| `ports`, `expose` | the first port inside the container |
| Traefik labels with `Host(...)` | `domains` |
| Named volumes | `volumes`, empty at first |
| Files of the server (`./config:/config`), `env_file`, build arguments, `privileged` | a note |

Whether a value is secret is guessed from its name and form. Look through `variables` before you commit the file.

## Data

Data is not copied for you. For Postgres, stop the application, copy the address of the new database from the project, and on the new
server run:

```bash
pg_dump --no-owner --no-acl "$OLD_URL" | docker exec -i ad-postgres psql -v ON_ERROR_STOP=1 "$NEW_URL"
```

The address must start with `postgresql://`, without `+asyncpg`.

## Dashboards and alerts

In Grafana, save a dashboard with **Export > JSON**, and all alert rules with **Alerting > Alert rules > Export**. Several files can
be imported at once.

- **Left out, with a note**: panels without an equivalent (maps, flame graphs, heatmaps), queries to anything but Prometheus and Loki,
  most transformations, and conditions between two values. Dashboards in the V2 format of Grafana must be exported as the classic one.
- Variables get lower-case names, and `=` with a variable becomes `=~`, because a filter here can match several values.
- A dashboard with more than 50 panels becomes several.
- An alert has one query and one limit. A Prometheus rule with a more complex condition becomes "it returns something".
- A dashboard or rule with a name that is taken is refused. The rest is saved.
- Channels are not imported: add them in **Alerts > Configuration**.

Queries are not run while importing. Labels may have other names here, so look at each dashboard once.

## Away from AutoDeploy

| What | Where | Formats |
|---|---|---|
| An environment | the project > **Export** | `autodeploy.yaml`, `docker-compose.yml` |
| A dashboard | the dashboard > **Export** | Grafana, `autodeploy.yaml` |
| All alert rules | **Alerts > Rules > Export** | Grafana, Prometheus, `autodeploy.yaml` |

Exports have the names of secrets, not their values. The Compose file starts its own databases and reads passwords and secrets from a
`.env` file next to it. The Grafana rules expect data sources with the ids `prometheus` and `loki`.

Scripts and [AI assistants](integrations.md) can use the same converters: `POST /api/v1/monitoring/convert` and
`POST /api/v1/github/convert/compose`.
