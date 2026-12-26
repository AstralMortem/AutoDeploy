# autodeploy.yaml

Put a file named `autodeploy.yaml` in the root of a GitHub repository. **New project > From GitHub** then reads it,
shows what it describes, asks for the secrets, and creates and deploys everything in one step.

```yaml
# Databases, caches and queues: a name of your choice, and postgres, redis or rabbitmq.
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
| `build_strategy` | `dockerfile` | `static` builds a website without a Dockerfile |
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

## Apply changes to the file

In the project, press **Recreate from file**. It reads the file again and shows what it describes. Then it:

- sets every application in the file to exactly what the file says. Settings changed in the panel are overwritten,
  and settings missing in the file get their defaults;
- adds new applications, services, variables and domains, and asks for secrets that have no value yet;
- deploys every application in the file again, also stopped ones.

Databases, caches and queues keep their data. Nothing is deleted: what you remove from the file, or added by hand,
stays until you delete it in the panel. The button also works for projects that were made by hand, and for other
environments: pick another branch for staging, for example. Applications and services are matched by name, so
a renamed one is a new one.

## Good to know

- **Never write a secret into the file.** Anyone who can read the repository can read it. List its name under `secrets`.
- A push does not apply changes to the file. See the next section.
- It is read from the branch you pick, and that branch is what the applications deploy.
- Everything is created, or nothing. An unknown or misspelled setting is an error, not ignored.
