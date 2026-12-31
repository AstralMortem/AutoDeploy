# AutoDeploy

Your own small Heroku or Railway on one Linux server. Connect a GitHub repository, press **Deploy**, and
AutoDeploy builds it, runs it in Docker, gives it a domain with HTTPS and deploys it again on every push.

**What you get**

- Deployments from GitHub, any public Git URL or a ready-made image, with live logs and one-click rollback
- Builds from your Dockerfile, or without one: the language is detected
- One file in your repository, [`autodeploy.yaml`](docs/autodeploy-yaml.md), that sets up a whole project
- A [**Deploy to AutoDeploy** button](docs/deploy-button.md) for the README of your project
- PostgreSQL, MySQL, MongoDB, Redis and RabbitMQ in one click; the connection URL is handed to your application
- A catalog of ready applications, such as Nextcloud, WordPress, Ghost, Vaultwarden, Umami and Grafana
- Commands on a schedule, with their output and an alert when one fails
- Domains with automatic HTTPS, and optional Cloudflare DNS
- A temporary copy of your environment for every pull request
- An [API](docs/api.md) with tokens for scripts and CI, and an [MCP server](docs/mcp.md) for AI assistants
- Daily backups, also to S3 storage, alerts to Slack or Discord, and an audit log
- Members who see only their own projects
- Optional metrics, traces and log history

> **Status:** new. Not yet tried for real: the installer on a clean server, a real GitHub App, Let's Encrypt
> and Cloudflare. Start on a server you can afford to lose. Details are in [What was never tried](docs/scope.md#what-was-never-tried).

## Install

On Ubuntu or Debian with root access, 2 GB of memory and ports 80 and 443 free:

```bash
curl -fsSL https://raw.githubusercontent.com/AstralMortem/AutoDeploy/main/scripts/install.sh | sudo bash
```

It takes the newest release. To read the script first, or to choose what to install, see
[Run a server](docs/operations.md#install).

Then follow [Getting started](docs/getting-started.md): DNS, the administrator, domains, and your first application. Without a
server you can [try it on your computer](docs/local.md).

## Documentation

| Read | To learn |
|---|---|
| [Getting started](docs/getting-started.md) | installing, and deploying a first application |
| [Concepts](docs/concepts.md) | projects, environments, applications, services, deployments |
| [Common tasks](docs/tasks.md) | where to find what in the panel |
| Guides | [projects](docs/projects.md), [applications](docs/applications.md), [deployments](docs/deployments.md), [variables](docs/variables.md), [databases](docs/databases.md), [domains](docs/domains.md), [GitHub](docs/github.md), [jobs](docs/jobs.md), [catalog](docs/catalog.md), [users](docs/users.md) |
| [autodeploy.yaml](docs/autodeploy-yaml.md) | describing a project in its repository |
| [Migration](docs/migration.md) | import from Docker Compose, Grafana and Prometheus, and export |
| [API](docs/api.md) and [MCP server](docs/mcp.md) | tokens, deploying from CI, connecting AI assistants |
| [Configuration](docs/configuration.md) and [scripts](docs/scripts.md) | every setting of the installation |
| [Run a server](docs/operations.md) | install options, [backups](docs/backups.md), [upgrades](docs/upgrades.md), [troubleshooting](docs/troubleshooting.md) |
| [Security](docs/security.md) | what is protected, and the known limits |
| [Observability](docs/observability.md) | metrics, traces and log history, [dashboards](docs/dashboards.md), [alerts](docs/alerts.md), [errors](docs/errors.md) |
| [Architecture](docs/architecture.md) and [decisions](docs/adr.md) | how it is built, and why |
| [Scope and status](docs/scope.md) | what it is for, what will not come, what was never tried |
| [Development](docs/development.md) | checks, folders, and publishing this documentation |

## License

[MIT](LICENSE)
