# Troubleshooting

## The platform

| Symptom | Look at |
|---|---|
| Nothing deploys, everything stays "queued" | `docker logs ad-worker` |
| The panel does not answer | `docker ps`, `docker logs ad-api`, `docker logs ad-traefik` |
| The panel does not answer on the IP address any more | once its domain works, it answers only there |
| Locked out by the login limit | wait 15 minutes |
| Disk almost full | `docker system df`. The build cache is limited by [`BUILD_CACHE`](configuration.md#builds) |
| `install.sh` says a port is used | stop the other program, or choose another port: `sudo HTTP_PORT=8080 ./scripts/install.sh` |
| "is not installed. Enable the services profile" | [add the shared services](operations.md#change-the-installation) |
| A new environment fails with a message about address pools | Docker has run out of networks, see [below](#too-many-environments) |

## A deployment fails

The reason is above the log of the deployment. The version before it keeps running.

| Message or symptom | Do |
|---|---|
| Health check fails | the application must listen on `0.0.0.0` and on the port in its settings. The log shows the last answer. A slow start needs a longer health timeout |
| No port, and it fails after some seconds | the container stopped. Its output is in the log |
| "Could not fetch" | the branch, tag or commit does not exist, or the GitHub App is not installed on the repository |
| "does not exist in" | the build context and Dockerfile path: the second is relative to the first |
| "Could not work out how to build" | the build **Automatic** found no known language or no start command. The log says what is missing; see [Build](applications.md#build) |
| "The build took longer than 30 minutes" | raise [`BUILD_TIMEOUT_MINUTES`](configuration.md#builds) |
| The build is killed without a message | it ran out of memory: raise [`BUILD_MEMORY_MB`](configuration.md#builds) |
| "postgres resource ... is provisioning" | the service is not ready yet, or failed. Look at it on the page of the project |

## A running application

| Symptom | Do |
|---|---|
| It crashes again and again | **Logs**. If it stops without a message, it may be over its memory limit |
| A changed variable has no effect | [deploy](concepts.md#when-a-change-applies) |
| It cannot reach another application | use its name and port, `http://api:8000`. Both must be in the same environment |
| Redis answers `NOPERM` | keys need the [prefix](databases.md#celery-with-the-shared-redis) |
| Files disappear with a deployment | they need a [volume](applications.md#volumes) |

## Domains and certificates

| Symptom | Do |
|---|---|
| "Waiting for DNS" | [read the message below the domain](domains.md#stays-on-waiting-for-dns) |
| No certificate | `docker logs ad-traefik`. Let's Encrypt needs port 80 from the internet |
| Redirect loop behind Cloudflare | set the SSL mode of the zone to **Full** |

## Monitoring

See [When something is missing](observability.md#when-something-is-missing).

## Too many environments

Every environment has a Docker network. An engine that was installed before AutoDeploy has room for about 30. `install.sh` only
sets this on an engine it installs itself. On another one, add this to `/etc/docker/daemon.json` and restart Docker, which
restarts all containers:

```json
{ "default-address-pools": [{ "base": "10.201.0.0/16", "size": 24 }] }
```

## Names of the containers

| Container | What |
|---|---|
| `ad-traefik` | traffic, HTTPS |
| `ad-api` | panel and API |
| `ad-worker` | builds, deployments, checks, backups |
| `ad-platform-db` | database of the platform |
| `ad-postgres`, `ad-redis`, `ad-rabbitmq`, `ad-mysql`, `ad-mongodb` | shared services |
| `buildx_buildkit_ad-builder0` | builds |
| `obs-*` | observability stack |
