# Run a server

This page: what to install, how much memory it takes, and how to add or remove parts. See also [Backups](backups.md),
[Upgrade](upgrades.md), [Troubleshooting](troubleshooting.md) and [Security](security.md).

## Install

Ubuntu or Debian, x86-64 or arm64, 1 GB of memory (2 GB with the shared services, 4 GB with observability)
and 10 GB of free disk.

```bash
curl -fsSL https://raw.githubusercontent.com/AstralMortem/AutoDeploy/main/scripts/install.sh | sudo bash
```

This puts the newest release into `/opt/autodeploy/source` and runs the installer from there. For settings write them after `sudo`:
`| sudo PROFILE=minimal bash`. Or get the source yourself, and read it first:

```bash
git clone https://github.com/AstralMortem/AutoDeploy.git && cd AutoDeploy
sudo ./scripts/install.sh                                              # asks what to install
sudo PROFILE=minimal ./scripts/install.sh                              # platform only
sudo PROFILE=full ./scripts/install.sh                                 # everything, whatever the memory
```

| Profile | Runs |
|---|---|
| `minimal` | the panel: api, worker, Traefik and their database |
| `standard` (default) | the panel, shared PostgreSQL, Redis and RabbitMQ; observability if the server has about 4 GB of memory |
| `full` | the same, with observability whatever the memory |

For a release it downloads ready images. For a branch, a changed checkout, or when there are none, it builds them on the
server, which takes some minutes.

Without a terminal, or with `--yes`, it asks nothing and installs `standard`. When a step fails, it shows the end of the output and
where the rest is. Running it again is safe: settings and data are kept.

Open the printed link and create the administrator. Then, in **Settings**: enter the panel domain and the
server IP. Until the domain works, the panel is plain HTTP, so do this before entering secrets.

Everything the installation keeps is in `/opt/autodeploy`: `platform.env` and `backups`.
**Copy `platform.env` somewhere else.** It has the encryption key; without it, stored secrets are lost.

## Change the installation

`PROFILE` and the other variables count on the first run only. Later, edit `/opt/autodeploy/platform.env` and run
`sudo ./scripts/install.sh` again. All settings are in [Configuration](configuration.md).

| To add | Set |
|---|---|
| shared PostgreSQL, Redis and RabbitMQ | `COMPOSE_PROFILES=services` |
| dashboards, metrics, traces, log history | `OBSERVABILITY=true` ([more](observability.md#turn-it-on)) |

### MySQL and MongoDB

They are not installed by default, because each needs about as much memory as the other services together.
Name the ones you want:

```bash
COMPOSE_PROFILES=services,mysql,mongodb
```

MongoDB needs a CPU with AVX. On an old or virtual CPU without it, its container does not start.

## Memory, measured when idle

| Part | Memory |
|---|---|
| Panel: api, worker, Traefik, database | 300-380 MB |
| Shared PostgreSQL, Redis, RabbitMQ | 160-190 MB |
| Shared MySQL | 200 MB |
| Shared MongoDB | 130 MB |
| Observability (Alloy, Loki, Prometheus, Tempo, Pyroscope, node-exporter) | 1.1 GB |
| A build | up to `BUILD_MEMORY_MB`, 2 GB by default |

Your applications come on top. **Infrastructure** in the panel shows the load of the server and the state of the shared services.

## How long things are kept

| What | Time |
|---|---|
| Logs of builds and deployments | 30 days |
| Output of containers | 3 files of 10 MB each; 3 days in Loki with observability |
| Audit log | a year |
| Events in **Activity** | 90 days |
| Webhooks from GitHub | 30 days |
| Images built here | the last 5 of each application |
| Backups | 7 on the server, 30 in the bucket; both can be changed |

## Uninstall

```bash
sudo ./scripts/uninstall.sh                  # removes containers, keeps data
sudo ./scripts/uninstall.sh --delete-data    # also deletes all volumes
```

Backups and `platform.env` are never deleted.
