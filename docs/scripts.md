# Scripts

In the folder `scripts` of the checkout. Run them as root. All explain themselves with `--help`, and `--yes` answers every question
with yes or the default.

## install.sh

Installs AutoDeploy, or applies a changed `platform.env`. Safe to run again.

```bash
sudo ./scripts/install.sh
sudo PROFILE=minimal HTTP_PORT=8080 ./scripts/install.sh --yes
```

| Variable | Default | Meaning |
|---|---|---|
| `PROFILE` | `standard` | `minimal`, `standard` or `full`: see [Install](operations.md#install) |
| `OBSERVABILITY` | by profile and memory | `true` or `false` |
| `HTTP_PORT`, `HTTPS_PORT` | `80`, `443` | |
| `AUTODEPLOY_HOME` | `/opt/autodeploy` | folder for settings and backups. If you change it, set it for every script |
| `AUTODEPLOY_REPO`, `AUTODEPLOY_REF` | this repository, the newest release | only when the script is piped from the internet: what to clone |

On Ubuntu and Debian it installs Docker if it is missing. On other systems install Docker with Compose and Buildx yourself; they are not
tested.

## upgrade.sh

Backs up, fetches the newest version, downloads or builds it, migrates and restarts. `AUTODEPLOY_REF` chooses a branch or tag. See
[Upgrade](upgrades.md).

## backup.sh

Makes a backup now and prints its folder. The worker has to run. See [Backups](backups.md).

## restore.sh

```bash
sudo ./scripts/restore.sh                # lists the backups on this server
sudo ./scripts/restore.sh <directory>    # restores one
```

Replaces the data of the whole server. For one database use the panel. See [Restore a whole server](backups.md#restore-a-whole-server).

## observability.sh

```bash
sudo ./scripts/observability.sh up                # start it, or apply changed settings
sudo ./scripts/observability.sh down              # stop it, keep its data
sudo ./scripts/observability.sh down --volumes    # stop it and delete its data
```

## uninstall.sh

```bash
sudo ./scripts/uninstall.sh                  # removes the platform and all applications, keeps volumes
sudo ./scripts/uninstall.sh --delete-data    # also deletes every volume
```

`platform.env` and backups always stay.
