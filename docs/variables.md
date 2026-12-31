# Variables

Environment variables of one application, in its **Variables** tab. Changes apply with the next deployment.

- **Import .env** adds and overwrites; other variables stay.
- **Secret**: the value is never shown again, not even to administrators, and is masked in the logs of deployments and
  jobs if it has at least 6 characters. Leave the field empty to keep the stored value.
- **Generate a random key** (the sparkles button of a row) fills in 64 random hexadecimal characters, for example for `SECRET_KEY`.
  It replaces the value in the field, and nothing is stored until you save. Copy the key before saving a secret if you need it elsewhere:
  turn **Secret** off to see it, and on again before you save.
- All values are stored encrypted, also those that are not secret.
- Each environment has its own values.

## While building

A variable is only there while the application runs, unless you tick **Build**. Then the build gets it too:

| | How the Dockerfile reads it |
|---|---|
| not secret | `ARG NAME`. The value can end up in the image |
| secret | `RUN --mount=type=secret,id=NAME,env=NAME ...`. The value is not in the image |

Never pass a password as a variable that is not secret. An **Automatic** build gets both as ordinary
environment variables, and keeps neither in the image. The build command of a static site gets neither: choose another build if it
needs variables.

## Variables you do not have to set

| Variable | When |
|---|---|
| `PORT` | the application has a port |
| `DATABASE_URL`, `MONGODB_URL`, `REDIS_URL`, `REDIS_KEY_PREFIX`, `CELERY_BROKER_URL` | a [service](databases.md) is linked. You choose the name of the first one |
| `SENTRY_DSN`, `SENTRY_ENVIRONMENT`, `SENTRY_RELEASE` | always, unless you set `SENTRY_DSN` yourself. See [Errors](errors.md) |
| `OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT` and others | the [observability stack](observability.md) runs |

A variable that you set yourself wins over `PORT` and `OTEL_*`.
