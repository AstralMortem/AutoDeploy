# Upgrade

```bash
sudo /opt/autodeploy/source/scripts/upgrade.sh   # installed with curl
sudo ./scripts/upgrade.sh                        # in your own checkout
```

It makes a [backup](backups.md), fetches the newest version, downloads or builds it, updates the database and restarts the panel. Applications and
their traffic keep running, except for a moment while Traefik restarts if its own settings changed.

- An installed release goes to the newest release. A checkout of a branch, such as `main`, goes to its newest commit.
- For a certain version: `sudo AUTODEPLOY_REF=<branch or tag> ./scripts/upgrade.sh`.
- A checkout with local changes is refused. See them with `git status`.
- New settings are added to `platform.env` with their defaults. Yours are never changed.
- Upgrades never add monitoring to a server that ran without it.

## Go back

The database only migrates forward, so going back means restoring:

1. Check out the old version: `git checkout <tag or commit>`.
2. Run `sudo ./scripts/install.sh`.
3. Run `sudo ./scripts/restore.sh` with the backup that the upgrade made.

## From versions with Grafana and GlitchTip

Earlier versions ran them; the panel does their work now. An upgrade removes their containers and public addresses, and:

- **keeps their data.** The installer prints the command that deletes it.
- **does not take over** your own Grafana dashboards, alert rules and contact points, nor errors in GlitchTip. Add a channel under
  **Alerts > Configuration**, or nobody is told when something breaks.
- An application with GlitchTip's DSN as its own `SENTRY_DSN` variable reports to nobody: delete the variable and
  deploy again.
- Lines in `platform.env` that start with `GRAFANA` or `GLITCHTIP`, and `TELEGRAM_CHAT_ID`, do nothing and can be deleted.

## From versions without permissions

Every member becomes an editor of every project that existed. Check **Members** on the page of each project.
