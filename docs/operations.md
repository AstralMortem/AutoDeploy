# Operations

## Install

Ubuntu or Debian, x86-64 or arm64, 1 GB of memory (2 GB with the shared services, 4 GB with observability)
and 10 GB of free disk.

```bash
git clone https://github.com/AstralMortem/AutoDeploy.git && cd AutoDeploy
sudo ./scripts/install.sh                                              # asks what to install
sudo PROFILE=minimal ./scripts/install.sh                              # platform only
sudo PROFILE=full ./scripts/install.sh                                 # everything, whatever the memory
```

Without a terminal, or with `--yes`, it asks nothing and installs Postgres, Redis and RabbitMQ, and from 4 GB of
memory also observability. Every script explains itself with `--help`; when a step fails, it shows the end of the
output and where the rest is.

Open the printed link and create the administrator. Then, in **Settings**: enter the panel domain and the
server IP. Until the domain works, the panel is plain HTTP, so do this before entering secrets.

Everything the installation keeps is in `/opt/autodeploy`: `platform.env` and `backups`.
**Copy `platform.env` somewhere else.** It has the encryption key; without it, stored secrets are lost.

These settings count on the first run. To add the shared services later, set `COMPOSE_PROFILES=services` in
`platform.env` and run `install.sh` again; for metrics, traces and log history set `OBSERVABILITY=true`
([more](observability.md#turn-it-on)).

MySQL and MongoDB are not installed by default, because each needs about as much memory as the other services together.
Name the ones you want, and run `install.sh` again:

```bash
COMPOSE_PROFILES=services,mysql,mongodb
```

MongoDB needs a CPU with AVX. On an old or virtual CPU without it, its container does not start.

## Memory, measured when idle

| Part | Memory |
|---|---|
| Panel: api, worker, Traefik, database | 300-380 MB |
| Shared Postgres, Redis, RabbitMQ | 160-190 MB |
| Shared MySQL | 200 MB |
| Shared MongoDB | 130 MB |
| Observability (Alloy, Loki, Prometheus, Tempo, Pyroscope, node-exporter) | 1.1 GB |
| A build | up to `BUILD_MEMORY_MB`, 2 GB by default |

The limits `BUILD_MEMORY_MB`, `BUILD_CPUS`, `BUILD_CONCURRENCY`, `BUILD_CACHE`, `BUILD_TIMEOUT_MINUTES`,
`POSTGRES_MEMORY_LIMIT`, `REDIS_MAXMEMORY`, `REDIS_MEMORY_LIMIT`, `RABBITMQ_MEMORY_LIMIT`, `MYSQL_MEMORY_LIMIT`,
`MYSQL_BUFFER_POOL`, `MONGODB_MEMORY_LIMIT` and `MONGODB_CACHE_GB` go into
`platform.env`. Memory and CPU of builds apply to a new build container:
`docker rm -f buildx_buildkit_ad-builder0`.

## Applications from the catalog

**Catalog** installs PostgreSQL, Grafana, pgAdmin, Mailpit, Gitea, n8n, WordPress and others from their official images on Docker Hub,
with volumes, a generated password and a deployment. The password is shown once; after that it is a secret of the application.

- With an apps domain they get an address on the internet at once, like every application with a port. Some of them make the **first
  visitor the administrator**. The catalog says so: open those right away.
- The tag names a major version. Deploying again gets its newest fixes; for another major version change the image in the settings, and
  read first how that application upgrades its data.
- Databases from the catalog are ordinary applications. Other applications of the environment reach them by their name, the
  internet does not. In a backup they are a copied volume, made while they run. Services under **Add service** are dumped properly, so
  prefer those for data that matters.
- To add one, describe it in `apps/api/autodeploy/github/presentation/catalog.yaml`: the format is that of `autodeploy.yaml`.

## Celery with the shared Redis

Applications share one Redis and may only use keys with their own prefix, given as `REDIS_KEY_PREFIX`:

```python
app = Celery(broker=os.environ["REDIS_URL"])
app.conf.broker_transport_options = {"global_keyprefix": os.environ["REDIS_KEY_PREFIX"]}
app.conf.result_backend_transport_options = {"global_keyprefix": os.environ["REDIS_KEY_PREFIX"]}
```

RabbitMQ needs no such setting: each resource is its own virtual host.

## Backups

Daily at 03:00 UTC, seven kept; both are changed in **Settings > Backups**. `sudo ./scripts/backup.sh` makes one
now. Every file is read back before a backup counts, and a failure raises an alert.

- Included: platform database, application databases, volumes, `platform.env`.
- Not included: Redis and RabbitMQ content, images (they are built again).
- Volumes are copied while applications run. A database that lives in a volume may be copied in the middle of
  a write: use the shared Postgres for data that matters, or stop the application for the backup.
- They contain the encryption key: store them like a password.

**Copy them off this server**, or a broken disk takes the backups too. In **Settings > Backups > Copy to a bucket** connect
any storage that speaks S3: AWS, Cloudflare R2, Backblaze B2, Hetzner, MinIO. Every backup is then copied after it is made, and
the bucket keeps its own number of them. A failed copy raises an alert and is made up for with the next one.

- Use a private bucket of its own, and a key that can only read, write, list and delete there.
- The files are not encrypted before they are sent. Turn on encryption in the bucket.
- One folder for each server. A folder that belongs to another server is refused.
- **Fetch** brings a copy back to this server, where it is restored like any other. On a new server take `platform.env` from the
  bucket first, install with it, connect the bucket and fetch.

One database or volume is restored in **Settings > Backups**. A whole server:

```bash
# on a new server: put platform.env from the backup into /opt/autodeploy first, then run install.sh
sudo ./scripts/restore.sh                # lists the backups on this server
sudo ./scripts/restore.sh /opt/autodeploy/backups/20261226-030000
```

This replaces the data and deploys every application again at the commit it was running.
Databases created after the backup stay in Postgres, unused.

## Upgrade

```bash
sudo ./scripts/upgrade.sh
```

Backs up, fetches, builds, migrates and restarts. Applications and their traffic keep running, except
for a moment while Traefik restarts if its own settings changed. Migrations only go forward. To go back: check out the old
version, run `install.sh`, then `restore.sh` with the backup that the upgrade made.

## When something is wrong

| Symptom | Look at |
|---|---|
| Nothing deploys, "worker" errors | `docker logs ad-worker` |
| The panel does not answer | `docker logs ad-api`, `docker logs ad-traefik`, `docker ps` |
| A domain stays on "Waiting for DNS" | its message in the Domains tab; port 80 must be open |
| No certificate | `docker logs ad-traefik`; Let's Encrypt needs port 80 from the internet |
| Disk almost full | `docker system df`; the build cache is limited by `BUILD_CACHE` |
| Locked out by the login limit | wait 15 minutes |

Log retention: build logs 30 days, audit log a year, events 90 days, application logs 3 x 10 MB per container
(3 days in Loki when observability is installed).

## Uninstall

`sudo ./scripts/uninstall.sh` removes containers and keeps data. `--delete-data` also deletes all volumes.
Backups and `platform.env` are never deleted.
