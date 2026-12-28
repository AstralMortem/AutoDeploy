# AutoDeploy

Your own small Heroku or Railway on one Linux server. Connect a GitHub repository, press **Deploy**, and
AutoDeploy builds it, runs it in Docker, gives it a domain with HTTPS and deploys it again on every push.

**What you get**

- Deployments from GitHub, any public Git URL or a ready-made image, with live logs and one-click rollback
- One file in your repository, [`autodeploy.yaml`](docs/autodeploy-yaml.md), that sets up a whole project
- PostgreSQL, MySQL, MongoDB, Redis and RabbitMQ in one click; the connection URL is handed to your application
- A catalog of ready applications, such as Grafana, pgAdmin, Gitea and WordPress
- Commands on a schedule, with their output and an alert when one fails
- Domains with automatic HTTPS, and optional Cloudflare DNS
- A temporary copy of your environment for every pull request
- An API with tokens for scripts and CI, and an [MCP server](docs/integrations.md) for AI assistants
- Daily backups, also to S3 storage, alerts to Slack or Discord, and an audit log
- Members who see only their own projects
- Optional metrics, traces and log history

> **Status:** new. Not yet tried for real: the installer on a clean server, a real GitHub App, Let's Encrypt
> and Cloudflare. Start on a server you can afford to lose. Details are in the [progress table](docs/PLAN.md#progress).

## Install

On Ubuntu or Debian with root access, 2 GB of memory and ports 80 and 443 free:

```bash
git clone https://github.com/AstralMortem/AutoDeploy.git
cd AutoDeploy
sudo ./scripts/install.sh
```

Then follow [Getting started](docs/getting-started.md): DNS, the administrator, domains, and your first application. Without a
server you can [try it on your computer](docs/local.md).

## Documentation

| Read | To learn |
|---|---|
| [Getting started](docs/getting-started.md) | installing, and deploying a first application |
| [Common tasks](docs/tasks.md) | where to find what in the panel |
| [autodeploy.yaml](docs/autodeploy-yaml.md) | describing a project in its repository |
| [Migration](docs/migration.md) | import from Docker Compose, Grafana and Prometheus, and export |
| [API and MCP](docs/integrations.md) | tokens, deploying from CI, connecting AI assistants |
| [Operations](docs/operations.md) | install options, backups, upgrades, troubleshooting |
| [Security](docs/security.md) | what is protected, and the known limits |
| [Observability](docs/observability.md) | dashboards, errors, metrics, traces and log history |
| [Architecture](docs/architecture.md) and [decisions](docs/adr.md) | how it is built, and why |
| [Plan](docs/PLAN.md) | scope, progress, and what comes later |
| [Development](docs/development.md) | checks, folders, and publishing this documentation |
