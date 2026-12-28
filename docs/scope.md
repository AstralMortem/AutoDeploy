# Scope and status

## What it is for

One server with several applications, such as a development server or the server of a small team. A developer installs AutoDeploy, connects
GitHub, picks a repository, adds a database and a worker, connects a domain and deploys. The platform builds, hands over
passwords, routes, gets certificates, collects logs, deploys again on push and rolls back.

## Rules that do not change

- One installation is for one team. There are no separate customers inside it.
- One server. Running applications on other servers will not come, and neither will Kubernetes.
- The API never builds anything and never reaches Docker. [Only the worker does](adr.md#4-only-the-worker-holds-the-docker-socket).
- No secrets in logs or in layers of images.
- Nothing is deleted while something else still needs it.

## Not there

These may come when somebody needs them:

- Docker Compose files run as they are. They can be [converted](migration.md#applications)
- Buildpacks: a repository needs a Dockerfile, or has to be a [static site](applications.md#build)
- Images from private registries
- Alerts by e-mail
- Cloudflare Tunnel
- OAuth for the [MCP server](mcp.md)
- Rate limits for API tokens, and tokens for one project only

## What was never tried

Everything has automatic tests, many of them against real Docker, databases and an S3 server. This was not tried yet:

| Part | What is missing |
|---|---|
| Installer, upgrade, restore | they ran as root in an Ubuntu container, not on a clean server. Installing Docker itself was not tried |
| GitHub | deploy on push, previews and checks ran against a simulated GitHub, not with a real App |
| Domains | certificates from Let's Encrypt, and the connection to Cloudflare |
| Backups in a bucket | AWS and other providers |
| Alerts | real Slack, Discord and Telegram |
| Copying a database | from a managed provider such as RDS |
| MCP server | behind HTTPS on a server. It was tried with Claude Code on one computer |
| This documentation | was never published as a website |

If you try one of them, please [open an issue](https://github.com/AstralMortem/AutoDeploy/issues) and tell how it went.
