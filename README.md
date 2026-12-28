# AutoDeploy

Your own small Heroku or Railway on one Linux server. Connect a GitHub repository, press **Deploy**, and
AutoDeploy builds it, runs it in Docker, gives it a domain with HTTPS and deploys it again on every push.

**What you get**

- Deployments from GitHub, any public Git URL or a ready-made image, with live logs and one-click rollback
- One file in your repository, [`autodeploy.yaml`](docs/autodeploy-yaml.md), that sets up a whole project
- PostgreSQL, MySQL, MongoDB, Redis and RabbitMQ in one click; the connection URL is handed to your application
- Domains with automatic HTTPS, and optional Cloudflare DNS
- A temporary copy of your environment for every pull request
- An API with tokens for scripts and CI, and an [MCP server](docs/integrations.md) for AI assistants
- Daily backups, alerts to Slack or Discord, and an audit log
- Optional metrics, traces and log history

> **Status:** new. Not yet tried for real: the installer on a clean server, a real GitHub App, Let's Encrypt
> and Cloudflare. Start on a server you can afford to lose. Details are in the [progress table](docs/PLAN.md#progress).

## Contents

1. [Install on a server](#1-install-on-a-server)
2. [Deploy your first application](#2-deploy-your-first-application)
3. [Common tasks](#3-common-tasks)
4. [Try it on your computer](#4-try-it-on-your-computer)
5. [How it works](#5-how-it-works)
6. [Develop AutoDeploy](#6-develop-autodeploy)

## 1. Install on a server

**You need**

- Ubuntu or Debian (x86-64 or arm64) with root access, 2 GB of memory and 10 GB of free disk
- Ports 80 and 443 free and open to the internet
- A domain, for HTTPS and GitHub. Without one you can still look around over plain HTTP

**Step 1. Point DNS at the server.** With `203.0.113.10` as the server's address:

| Record | Type | Value | For |
|---|---|---|---|
| `panel.example.com` | A | `203.0.113.10` | the AutoDeploy panel |
| `*.apps.example.com` | A | `203.0.113.10` | your applications |

**Step 2. Run the installer.** It installs Docker if it is missing, asks two questions, and is safe to run again.

```bash
git clone https://github.com/AstralMortem/AutoDeploy.git
cd AutoDeploy
sudo ./scripts/install.sh
```

**Step 3. Create the administrator.** Open the link the installer prints: `http://<server-ip>/setup?token=...`

**Step 4. Set the domains.** In **Settings > Platform**, fill in:

- Panel domain: `panel.example.com`
- Applications domain: `apps.example.com`
- Server public IP: `203.0.113.10`

After a minute the panel is at `https://panel.example.com`. Do this before you enter any secrets.

**Step 5. Save the encryption key.** Copy `/opt/autodeploy/platform.env` to a safe place away from the server.
Without it, stored passwords and variables cannot be read again.

To install less (no databases) or more (metrics and traces), see [the install options](docs/operations.md#install).

## 2. Deploy your first application

The example is a FastAPI application with a database and a Celery worker. Its repository needs a `Dockerfile`.

1. **Connect GitHub.** Open **GitHub**, create the GitHub App, and install it on the repositories you want to deploy.
2. **Create a project.** On **Overview**, press **New project** and choose **Empty**. It starts with an environment
   named `production`.
3. **Add a database.** In the project, press **Add service** and choose PostgreSQL. Do the same for Redis.
4. **Add the application.** Press **New application**, then choose the repository and branch. Set the **port** your
   application listens on (it must listen on `0.0.0.0`) and, if it has one, a **health check path** such as `/health`.
5. **Give it the database.** In the application's **Services** tab, attach PostgreSQL and Redis. It receives
   `DATABASE_URL`, `REDIS_URL` and `REDIS_KEY_PREFIX` as environment variables.
6. **Add your own settings** in the **Variables** tab. You can paste a whole `.env` file.
7. **Press Deploy** and watch the log. The address is in the **Domains** tab.
8. **Add the worker** as a second application from the same repository: leave the port empty and set the start command,
   for example `celery -A app.worker worker`. Attach the same services.

From now on, every push to that branch deploys. If a new version fails its health check, the old one keeps running.

**To skip steps 2 to 8**, describe all of this in an [`autodeploy.yaml`](docs/autodeploy-yaml.md) in the repository. Then
press **New project**, pick the repository, enter the secrets and press **Create and deploy**.

Celery needs one extra setting with the shared Redis: see [Celery with the shared Redis](docs/operations.md#celery-with-the-shared-redis).

## 3. Common tasks

| I want to | Do this |
|---|---|
| Go back to an earlier version | Application > **Deployments** > **Roll back to this** |
| Use my own domain | Application > **Domains**, then create the DNS record it shows |
| Deploy a website without a Dockerfile | New application > Build: **Static site** |
| Deploy only when some folders change | Application > **Settings** > *Only when these paths change* |
| Apply a changed `autodeploy.yaml` | Project > **Recreate from file** |
| Run Grafana, pgAdmin, WordPress, a database server… | **Catalog** > **Install** |
| Give a colleague one project only | **Settings > Users**, then **Members** on the page of the project |
| Fill a database with the data of another server | Project > the service > **Copy data** |
| Run a command every night | Application > **Jobs** |
| Preview pull requests | Project > pick a staging environment > *Create previews for pull requests* |
| Reach another application in the environment | Use its name as the host: `http://api:8000` |
| Restore one database | **Settings > Backups** |
| Get alerts in Slack, Discord or Telegram | **Alerts > Configuration** |
| Use the API, or connect an AI assistant | **Account > API tokens**, then see [API and MCP](docs/integrations.md) |
| Copy backups off the server | **Settings > Backups > Copy to a bucket** |
| Back up now | `sudo ./scripts/backup.sh` |
| Upgrade | `sudo ./scripts/upgrade.sh` |
| Move here from another platform | [Migration](docs/migration.md) |
| Move to a new server | [Restore a whole server](docs/operations.md#backups) |
| Remove everything | [Uninstall](docs/operations.md#uninstall) |

Something does not work? Start with [When something is wrong](docs/operations.md#when-something-is-wrong).

**Backups stay on the server until you copy them elsewhere**, and they do not include Redis or RabbitMQ content.

## 4. Try it on your computer

Needs Docker with Compose and Buildx. No domain or root access; GitHub and HTTPS do not work this way.

```bash
mkdir -p .local
cat > .local/platform.env <<EOF
AUTODEPLOY_HOME=$PWD/.local
AUTODEPLOY_SOURCE=$PWD
HTTP_PORT=8080
HTTPS_PORT=8443
SETUP_TOKEN=local
SECRET_KEY=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')
PLATFORM_DB_PASSWORD=local
POSTGRES_PASSWORD=local
REDIS_PASSWORD=local
RABBITMQ_PASSWORD=local
COMPOSE_PROFILES=services
EOF
docker compose --env-file .local/platform.env up -d --build --wait
```

Open <http://localhost:8080/setup?token=local>. A quick first deployment: a new application from the **Prebuilt image**
`nginx:alpine` with port `80`. To see it in the browser, add the domain `web.localhost` with HTTPS off and open
<http://web.localhost:8080>.

To remove it with all its data:

```bash
AUTODEPLOY_HOME=$PWD/.local ./scripts/uninstall.sh --delete-data
sudo rm -r .local   # settings and backups
```

## 5. How it works

```mermaid
flowchart LR
  U[Browser, GitHub] --> T[Traefik<br/>HTTPS and routing]
  T --> A[Panel and API]
  T --> C[Your applications]
  A --> D[(Platform database<br/>and job queue)]
  W[Worker] --> D
  W -->|builds, starts, stops| C
  C --> S[(Shared PostgreSQL,<br/>Redis, RabbitMQ,<br/>MySQL, MongoDB)]
```

The API only records what should happen. The worker does it, and is the only part that can control Docker. Every
environment has its own network, so projects cannot reach each other.

| Read | To learn |
|---|---|
| [autodeploy.yaml](docs/autodeploy-yaml.md) | describing a project in its repository |
| [Migration](docs/migration.md) | import from Docker Compose, Grafana and Prometheus, and export |
| [API and MCP](docs/integrations.md) | tokens, deploying from CI, connecting AI assistants |
| [Operations](docs/operations.md) | install options, backups, upgrades, troubleshooting |
| [Security](docs/security.md) | what is protected, and the known limits |
| [Observability](docs/observability.md) | dashboards, errors, metrics, traces and log history |
| [Architecture](docs/architecture.md) and [decisions](docs/adr.md) | how it is built, and why |
| [Plan](docs/PLAN.md) | scope, progress, and what comes later |

## 6. Develop AutoDeploy

Needs Docker, [uv](https://docs.astral.sh/uv/), Node.js 24 and pnpm 12.

```bash
(cd apps/web && pnpm install)
make -j check       # backend: tests, formatting, types, module boundaries. Starts its own test databases in Docker
make observability  # configuration of the observability stack
make scripts        # the scripts in scripts/
make -j web-check   # frontend: lint and types
make migration m="add things"   # after changing a database model
```

To see a change in the panel, run the `docker compose` command from [section 4](#4-try-it-on-your-computer) again.

| Path | Contains |
|---|---|
| `apps/api` | API and worker: Python, FastAPI, SQLAlchemy |
| `apps/web` | Panel: Nuxt 4, Nuxt UI |
| `scripts` | install, upgrade, backup, restore, uninstall |
| `observability` | Loki, Prometheus, Tempo, Pyroscope and Alloy: configuration |
