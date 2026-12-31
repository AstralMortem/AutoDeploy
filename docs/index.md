# AutoDeploy

Your own small Heroku or Railway on one Linux server. Connect a GitHub repository, press **Deploy**, and
AutoDeploy builds it, runs it in Docker, gives it a domain with HTTPS and deploys it again on every push.

**What you get**

- [Deployments](deployments.md) from GitHub, any public Git URL or a ready-made image, with live logs and one-click rollback
- One file in your repository, [`autodeploy.yaml`](autodeploy-yaml.md), that sets up a whole project
- A [**Deploy to AutoDeploy** button](deploy-button.md) for the README of your project
- [PostgreSQL, MySQL, MongoDB, Redis and RabbitMQ](databases.md) in one click; the connection URL is handed to your application
- A [catalog](catalog.md) of ready applications, such as Nextcloud, WordPress, Ghost, Vaultwarden, Umami and Grafana
- [Commands on a schedule](jobs.md), with their output and an alert when one fails
- [Domains](domains.md) with automatic HTTPS, and optional Cloudflare DNS
- A [temporary copy](github.md#previews-of-pull-requests) of your environment for every pull request
- An [API](api.md) with tokens for scripts and CI, and an [MCP server](mcp.md) for AI assistants
- Daily [backups](backups.md), also to S3 storage, [alerts](alerts.md) to Slack or Discord, and an audit log
- [Members](users.md) who see only their own projects
- Optional [metrics, traces and log history](observability.md)

> **New software:** Not yet tried for real: the installer on a clean server, a real GitHub App, Let's Encrypt and Cloudflare.
> Start on a server you can afford to lose. The full list is in [What was never tried](scope.md#what-was-never-tried).

## Where to start

| I want to | Read |
|---|---|
| Install it and deploy something | [Getting started](getting-started.md) |
| Look around without a server | [Try it on your computer](local.md) |
| Understand the words in the panel | [Concepts](concepts.md) |
| Find out how to do one thing | [Common tasks](tasks.md) |
| Describe a project in its repository | [autodeploy.yaml](autodeploy-yaml.md) |
| Move here from another platform | [Migration](migration.md) |
| Use it from scripts, CI or an AI assistant | [API](api.md) and [MCP server](mcp.md) |
| Back up, upgrade or repair a server | [Run a server](operations.md) |

## How it works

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
environment has its own network, so projects cannot reach each other. More in [Architecture](architecture.md).
