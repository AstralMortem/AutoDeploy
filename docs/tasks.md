# Common tasks

Where to find what in the panel.

| I want to | Do this |
|---|---|
| Go back to an earlier version | Application > **Deployments** > [**Roll back to this**](deployments.md#roll-back) |
| Use my own domain | Application > **Domains**, then create its DNS record: [Domains](domains.md) |
| Deploy a website without a Dockerfile | New application > Build: **Static site** |
| Let others deploy my project | a [button](deploy-button.md) in its README |
| Deploy without a Dockerfile | New application > Build: **Automatic** |
| Deploy only when some folders change | Application > **Settings** > *Only when these paths change* |
| Apply a changed `autodeploy.yaml` | Project > **Recreate from file** |
| Run Grafana, pgAdmin, WordPress, a database server… | **Catalog** > **Install** |
| Give a colleague one project only | **Settings > Users**, then **Members** on the page of the project |
| Fill a database with the data of another server | Project > the service > **Copy data** |
| Run a command every night | Application > **Jobs** |
| [Preview pull requests](github.md#previews-of-pull-requests) | Project > pick a staging environment > *Create previews for pull requests* |
| Reach another application in the environment | Use its name as the host: `http://api:8000` |
| Restore one database | [**Settings > Backups**](backups.md#restore-one-database-or-volume) |
| Get alerts in Slack, Discord or Telegram | **Alerts > Configuration** |
| Use the API, or connect an AI assistant | **Account > API tokens**, then see [API](api.md) and [MCP server](mcp.md) |
| Copy backups off the server | **Settings > Backups > Copy to a bucket** |
| Back up now | `sudo ./scripts/backup.sh` |
| Upgrade | `sudo ./scripts/upgrade.sh` |
| Move here from another platform | [Migration](migration.md) |
| Move to a new server | [Move to a new server](backups.md#move-to-a-new-server) |
| Remove everything | [Uninstall](operations.md#uninstall) |

Something does not work? Start with [Troubleshooting](troubleshooting.md).

**Backups stay on the server until you copy them elsewhere**, and they do not include Redis or RabbitMQ content.
