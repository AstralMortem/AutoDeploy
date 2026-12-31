# autodeploy.yaml

Describes a whole project in one file. Put it, named `autodeploy.yaml`, in the root of a GitHub repository. **New project > GitHub** then reads it,
shows what it describes, asks for the secrets, and creates and deploys everything in one step. **Generate** next to a secret fills in
a random key of 64 hexadecimal characters. Use it for keys of your own, such as `SECRET_KEY`, not for those that another service gave you.

```yaml
# Databases, caches and queues: a name of your choice, and postgres, mysql, mongodb, redis or rabbitmq.
services:
  db: postgres
  cache: redis

applications:
  api:
    port: 8000
    health_path: /health
    services:
      - cache # injects REDIS_URL and REDIS_KEY_PREFIX
      - name: db # the long form, to change the variable or the start of the URL
        variable: DATABASE_URL
        scheme: postgresql+asyncpg
    variables: &variables
      LOG_LEVEL: info
    secrets: [SECRET_KEY] # only the name; the value is asked for
    domains: [api.example.com]

  worker:
    start_command: celery -A app.worker worker
    services: [db, cache]
    variables: *variables
    secrets: [SECRET_KEY]
```

The smallest useful file, for a repository with a `Dockerfile`:

```yaml
applications:
  web:
    port: 8000
```

## Settings of an application

All are optional. An application without a `port` is a worker: it gets no domain.

| Setting | Default | Meaning |
|---|---|---|
| `port` | none | the port it listens on, on `0.0.0.0` |
| `health_path`, `health_timeout` | none, `60` | a new version goes live once this path answers, within so many seconds |
| `start_command` | from the image | |
| `build_context`, `dockerfile_path` | `.`, `Dockerfile` | the second is relative to the first |
| `build_strategy` | `dockerfile` | `static` builds a website without a Dockerfile, `auto` [detects the language](applications.md#build) |
| `build_command`, `static_output` | none, `dist` | for `static` |
| `image` | none | run this image instead of building the repository |
| `auto_deploy`, `watch_paths` | `true`, `[]` | deploy on push, and only when these paths change |
| `memory_mb`, `cpus` | `512`, `1` | limits |
| `metrics_port`, `metrics_path` | none, `/metrics` | |
| `volumes` | `[]` | list of `{name: data, path: /data}`; needs `strategy: recreate` |
| `strategy` | `rolling` | `recreate` stops the old version first |
| `services` | `[]` | names from `services` above; their URLs are injected |
| `variables` | `{}` | plain values, visible in the panel |
| `secrets` | `[]` | names only. Applications that use the same name get the same value |
| `domains` | `[]` | in addition to the generated one |
| `jobs` | `[]` | commands on a schedule, see below |

## Scheduled jobs

```yaml
applications:
  api:
    port: 8000
    jobs:
      - name: clear-sessions
        command: python manage.py clearsessions
        schedule: "0 3 * * *" # minute, hour, day, month, weekday, in UTC
        timeout_minutes: 10 # default 60
      - name: import # without a schedule: started by hand
        command: python manage.py import
```

A job runs in a container of its own, with the image, variables, services, volumes and limits of the running version of the
application. Its output is in the application's **Jobs** tab, and a scheduled job that fails raises an alert.

- It does not start while its last run is still going, or while the application is stopped or not deployed.
- When the server was down, one run makes up for those missed in the last hour.
- In pull request previews jobs run only by hand.
- The image needs a shell (`sh`).

## Dashboards and alerts

Optional, and shown under **Monitoring** and **Alerts**. They need the [observability stack](observability.md).

```yaml
applications:
  api:
    port: 8000
    metrics_port: 8000

dashboards:
  Overview:
    description: How the shop is doing
    variables:
      - { name: env, title: Environment, field: env, selector: 'up{service="$project-api"}' }
    panels:
      - title: Requests per second
        queries:
          - expression: sum by (status) (rate(http_requests_total{service="$project-api", env=~"$env"}[$__rate_interval]))
            label: "{{status}}"
      - title: Errors in the logs
        kind: logs
        source: loki
        width: 12
        queries:
          - expression: '{service="$project-api", env=~"$env", level="error"}'

alerts:
  Orders fail:
    expression: sum(rate(orders_failed_total{service="$project-api", env="production"}[5m]))
    threshold: 0.1
    minutes: 10
    severity: critical
    description: Look at the payment provider first
```

- **`$project-api`** is the application `api` in metrics, logs and traces: their `service` label has the project's name in
  front. The project is named when it is created, so the file cannot know it.
- They belong to the project, not to one environment. Choose the environment with the label `env`, as above.
- In the panel their names start with the project's name: `shop: Overview`. So two projects never share one, and after
  renaming a project the next **Recreate from file** makes new ones.
- **Only an administrator can create or change them**, because a query can read the logs of every project. When somebody
  else applies the file, they are left out and the panel says so.
- The queries themselves are not checked. One that does not work shows its error in the panel, or under **Alerts > Rules**.

Settings of a panel:

| Setting | Default | Meaning |
|---|---|---|
| `title` | required | |
| `kind` | `line` | `line`, `stat` (current values), `table`, `logs`, `text` |
| `source` | `prometheus` | or `loki` |
| `queries` | `[]` | up to 12 of `expression`, `label`, `unit`, `warn_at`, `critical_at` |
| `text`, `description` | none | the first is for `kind: text` |
| `width`, `height` | `6`, `240` | 3, 4, 6, 8 or 12 of 12 columns; 120, 240 or 400 pixels |

A variable has `name`, `title`, `kind` (`label` or `text`), `source`, `field` (the label whose values are offered) and
`selector`. How queries use them: [Dashboards](dashboards.md#panels).

Settings of an alert:

| Setting | Default | Meaning |
|---|---|---|
| `expression`, `threshold` | required | |
| `source` | `prometheus` | or `loki` |
| `above` | `true` | `false`: values below the threshold are the bad ones |
| `minutes` | `5` | how long, before anybody is told |
| `severity` | `warning` | or `critical` |
| `unit` | `number` | also `percent`, `ratio`, `bytes`, `bytes_per_second`, `seconds`, `state`; the same for panels |
| `description` | none | what to do about it; part of the message |
| `enabled` | `true` | |

## Apply changes to the file

In the project, press **Recreate from file**. It reads the file again and shows what it describes. Then it:

- sets every application in the file to exactly what the file says. Settings changed in the panel are overwritten,
  and settings missing in the file get their defaults;
- does the same with the dashboards and alert rules in the file, if you are an administrator;
- adds new applications, services, variables and domains, and asks for secrets that have no value yet;
- deploys every application in the file again, also stopped ones.

Databases, caches and queues keep their data. Nothing is deleted: what you remove from the file, or added by hand,
stays until you delete it in the panel. That also holds for dashboards and alert rules of a deleted project. The button also works for projects that were made by hand, and for other
environments: pick another branch for staging, for example. Everything is matched by name, so
a renamed one is a new one.

## Good to know

- Others can deploy your public repository with a [button](deploy-button.md) in its README.
- You need not write it by hand: it can be made from a `docker-compose.yml`, or exported from a project. See
  [migration](migration.md).
- **Never write a secret into the file.** Anyone who can read the repository can read it. List its name under `secrets`.
- A push does not apply changes to the file: press [**Recreate from file**](#apply-changes-to-the-file).
- It is read from the branch you pick, and that branch is what the applications deploy.
- Everything is created, or nothing. An unknown or misspelled setting is an error, not ignored.

## Limits

| What | At most |
|---|---|
| Size of the file | 64 KB |
| `services`, `applications` | 20 each |
| `dashboards`, `alerts` | 10 and 50 |
| Of one application: `services`, `domains`, `volumes`, `jobs` | 20 each |
| Of one application: `variables`, `secrets` | 200 and 100 |

Names of services and applications have only lowercase letters, digits and dashes, start with a letter, and are at most 40 characters
long. `postgres`, `redis`, `rabbitmq`, `mysql`, `mongodb`, `alloy`, `traefik` and `localhost` cannot be names of applications.
