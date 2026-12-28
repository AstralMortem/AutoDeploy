# AutoDeploy

Your own small Heroku or Railway on one Linux server. Connect a GitHub repository, press **Deploy**, and
AutoDeploy builds it, runs it in Docker, gives it a domain with HTTPS and deploys it again on every push.

**What you get**

- Deployments from GitHub, any public Git URL or a ready-made image, with live logs and one-click rollback
- One file in your repository, [`autodeploy.yaml`](autodeploy-yaml.md), that sets up a whole project
- PostgreSQL, MySQL, MongoDB, Redis and RabbitMQ in one click; the connection URL is handed to your application
- A catalog of ready applications, such as Grafana, pgAdmin, Gitea and WordPress
- Commands on a schedule, with their output and an alert when one fails
- Domains with automatic HTTPS, and optional Cloudflare DNS
- A temporary copy of your environment for every pull request
- An API with tokens for scripts and CI, and an [MCP server](integrations.md) for AI assistants
- Daily backups, also to S3 storage, alerts to Slack or Discord, and an audit log
- Members who see only their own projects
- Optional metrics, traces and log history

> **Status:** new. Not yet tried for real: the installer on a clean server, a real GitHub App, Let's Encrypt
> and Cloudflare. Start on a server you can afford to lose. Details are in the [progress table](PLAN.md#progress).

## Where to start

| I want to | Read |
|---|---|
| Install it and deploy something | [Getting started](getting-started.md) |
| Look around without a server | [Try it on your computer](local.md) |
| Find out how to do one thing | [Common tasks](tasks.md) |
| Describe a project in its repository | [autodeploy.yaml](autodeploy-yaml.md) |
| Move here from another platform | [Migration](migration.md) |
| Use it from scripts, CI or an AI assistant | [API and MCP](integrations.md) |
| Back up, upgrade or repair a server | [Operations](operations.md) |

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
environment has its own network, so projects cannot reach each other.
