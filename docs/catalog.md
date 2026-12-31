# Catalog

**Catalog** installs ready applications from their official images, with volumes, generated passwords and a first deployment.

| Category | Applications |
|---|---|
| Databases | PostgreSQL, MySQL, MariaDB, MongoDB, Redis, RabbitMQ, Meilisearch, S3 storage |
| Tools | Adminer, pgAdmin, Mailpit, Gitea |
| Monitoring | Grafana, Uptime Kuma, Umami, Metabase |
| Applications | n8n, WordPress, Ghost, Nextcloud, Vaultwarden, Directus, NocoDB, Open WebUI, Memos, Actual Budget, FreshRSS |

Press **Install**, choose a name, and where it goes: a new project (administrators only) or an environment that exists.
The password is shown **once**. After that it is a secret variable of the application.

## Before you install

- With an [applications domain](domains.md#set-up-once) an installed web application gets an address on the internet at once. Some of
  them make the **first visitor the administrator**. The catalog says so: open those right away.
- Databases from the catalog are ordinary applications. Other applications of the environment reach them by their name, the internet
  does not.
- In a [backup](backups.md) such a database is a copied volume, made while it runs. Services under **Add service** are dumped
  properly, so prefer [those](databases.md) for data that matters.

## Updates

The tag of the image names a major version. **Deploy** again gets its newest fixes. Vaultwarden, NocoDB, Open WebUI and Actual Budget
have no such tag: for them it gets the newest version, so make a backup first. For another major version change the image in
the settings, and read first how that application upgrades its data.

## Not in the list

Any public image works: create an [application](applications.md) with the source **Image**. To add an entry to the catalog itself, describe it
in `apps/api/autodeploy/github/presentation/catalog.yaml`. The format is that of [`autodeploy.yaml`](autodeploy-yaml.md).
