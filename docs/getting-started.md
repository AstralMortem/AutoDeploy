# Getting started

Two parts: install AutoDeploy on a server, then deploy a first application.

## Install on a server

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
curl -fsSL https://raw.githubusercontent.com/AstralMortem/AutoDeploy/main/scripts/install.sh | sudo bash
```

**Step 3. Create the administrator.** Open the link the installer prints: `http://<server-ip>/setup?token=...`

**Step 4. Set the domains.** In **Settings > Platform**, fill in:

- Panel domain: `panel.example.com`
- Applications domain: `apps.example.com`
- Server public IP: `203.0.113.10`

After a minute the panel is at `https://panel.example.com`. Do this before you enter any secrets.

**Step 5. Save the encryption key.** Copy `/opt/autodeploy/platform.env` to a safe place away from the server.
Without it, stored passwords and variables cannot be read again.

To install less (no databases) or more (metrics and traces), see [the install options](operations.md#install).

## Deploy your first application

The example is a FastAPI application with a database and a Celery worker. Its repository has a `Dockerfile`; without one,
choose the [build](applications.md#build) **Automatic**.

1. **Connect GitHub.** Open **GitHub**, create the GitHub App, and install it on the repositories you want to deploy.
   See [GitHub](github.md).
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

**To skip steps 2 to 8**, describe all of this in an [`autodeploy.yaml`](autodeploy-yaml.md) in the repository. Then
press **New project**, pick the repository, enter the secrets and press **Create and deploy**.

Celery needs one extra setting with the shared Redis: see [Celery](databases.md#celery-with-the-shared-redis).

## Next

- [Concepts](concepts.md): how projects, environments, applications and services fit together
- [Backups](backups.md): copy them off the server
- [Alerts](alerts.md): get told when something breaks
- [Users and access](users.md): let colleagues in
