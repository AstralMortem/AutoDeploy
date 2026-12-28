# Backups

A backup is made daily at 03:00 UTC, and seven are kept. Change both in **Settings > Backups**. Every file is read back before
a backup counts, and a failure raises an [alert](alerts.md).

Make one now with **Back up now**, or on the server with `sudo ./scripts/backup.sh`.

| Included | Not included |
|---|---|
| the platform database: projects, settings, dashboards, users | content of Redis and RabbitMQ |
| databases of applications: PostgreSQL, MySQL, MongoDB | images: they are built or pulled again |
| volumes of applications | metrics, traces and log history |
| `platform.env`, with the encryption key | |

- Volumes are copied while applications run. A database that lives in a volume may be copied in the middle of
  a write: use a shared [service](databases.md) for data that matters, or stop the application for the backup.
- A backup contains the encryption key: store it like a password.
- On the server they are in `/opt/autodeploy/backups/<time>`.

## Copy them off this server

Otherwise a broken disk takes the backups too. In **Settings > Backups > Copy to a bucket** connect
any storage that speaks S3: AWS, Cloudflare R2, Backblaze B2, Hetzner, MinIO. Every backup is then copied after it is made, and
the bucket keeps its own number of them. A failed copy raises an alert and is made up for with the next one.

- Use a private bucket of its own, and a key that can only read, write, list and delete there.
- The files are not encrypted before they are sent. Turn on encryption in the bucket.
- One folder for each server. A folder that belongs to another server is refused.
- For Cloudflare R2 the region is `auto`.

> **Note:** Tested against a real S3 server, but not against AWS or another provider.

## Restore one database or volume

**Settings > Backups**, open a backup, and press **Restore** next to the part. It replaces the current content; data that is newer is
lost. Applications that use it are stopped meanwhile.

A backup that is only in the bucket needs **Fetch** first. It brings the copy back to this server.

## Restore a whole server

```bash
sudo ./scripts/restore.sh                # lists the backups on this server
sudo ./scripts/restore.sh /opt/autodeploy/backups/20261226-030000
```

This replaces the data and deploys every application again at the commit it was running.
Databases created after the backup stay in PostgreSQL, unused.

## Move to a new server

1. Copy the backup to the new server. If it is in a bucket, take only its `platform.env` for now.
2. Put `platform.env` from the backup into `/opt/autodeploy`.
3. Run `sudo ./scripts/install.sh`. It keeps that file, and with it the encryption key.
4. From a bucket: create an administrator, connect the bucket in **Settings > Backups** and press **Fetch**.
5. Run `sudo ./scripts/restore.sh <directory of the backup>`.
6. Point the DNS records to the new server, and change the public IP in **Settings > Platform**.

Try this once before you need it.
