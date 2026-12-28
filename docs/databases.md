# Databases, caches and queues

The server runs one PostgreSQL, Redis and RabbitMQ for all applications, and MySQL and MongoDB if you
[turn them on](operations.md#mysql-and-mongodb). **Add service** on the page of a project gives an environment its own part
of one, with its own password. That takes much less memory than a server for each application.

| Service | You get | Variables of a linked application |
|---|---|---|
| PostgreSQL | a database and a role, at most 50 connections | `DATABASE_URL` |
| MySQL | a database and a user | `DATABASE_URL` |
| MongoDB | a database and a user | `MONGODB_URL` |
| Redis | keys with a prefix of your own | `REDIS_URL`, `REDIS_KEY_PREFIX` |
| RabbitMQ | a virtual host and a user | `CELERY_BROKER_URL` |

If you need another version, an extension or a server of your own, install one from the [catalog](catalog.md).

## Give it to an application

In the application's **Services** tab, attach the service, and deploy. Several applications can use the same one, if they
are in the same environment.

Some libraries want their driver in the address. Choose it as the **URL scheme**:

| Service | Schemes, the first is the default |
|---|---|
| PostgreSQL | `postgresql`, `postgresql+asyncpg`, `postgresql+psycopg`, `postgres` |
| MySQL | `mysql`, `mysql+pymysql`, `mysql+aiomysql`, `mysql+asyncmy`, `mysql2` |
| MongoDB | `mongodb` |
| Redis | `redis` |
| RabbitMQ | `amqp` |

An application that uses two databases of the same kind needs another variable name for one of them. That can be set in
[`autodeploy.yaml`](autodeploy-yaml.md) or with the [API](api.md).

## Password

- **Show connection details** (the eye) shows the address with the password. The hostnames in it only work inside the
  environment.
- **Rotate password** makes a new one. Applications that use the service are deployed again with it.

## Celery with the shared Redis

Applications share one Redis and may only use keys with their own prefix, given as `REDIS_KEY_PREFIX`:

```python
app = Celery(broker=os.environ["REDIS_URL"])
app.conf.broker_transport_options = {"global_keyprefix": os.environ["REDIS_KEY_PREFIX"]}
app.conf.result_backend_transport_options = {"global_keyprefix": os.environ["REDIS_KEY_PREFIX"]}
```

Other libraries need the same: put the prefix in front of every key. RabbitMQ needs no such setting.

Redis has 256 MB for everybody by default, and refuses writes when it is full, instead of deleting keys. Change
[`REDIS_MAXMEMORY`](configuration.md#shared-services) if that is not enough.

## Copy data from another server

For PostgreSQL, MySQL and MongoDB, press **Copy data** next to the service and enter the address of the other database, with its
password. Everything in the database here is replaced. How to prepare and what is not copied:
[Migration](migration.md#data).

## Backups

PostgreSQL, MySQL and MongoDB are part of the daily [backup](backups.md), and one database can be restored on its own.
**Redis and RabbitMQ are not backed up.** Keep nothing in them that you cannot lose.

## Delete

Detach the service from all applications first. Deleting it deletes its data.
