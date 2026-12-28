# Security model

The operator is trusted. Repository code, Dockerfiles, app containers and the internet are not.
An administrator or an editor of a project can run containers on the server, so give these only to people you
would give a shell. Permissions keep colleagues out of each other's projects. They do not hold back an attacker.

## Permissions

| | Administrator | Editor of a project | Viewer of a project |
|---|---|---|---|
| Projects they see | all | only those they were added to | only those they were added to |
| Applications, variables, databases, domains, jobs | change | change | look |
| Passwords of databases | show | show | no |
| Create, rename and delete projects, choose their members | yes | no | no |
| Dashboards and alert rules | change all | look at those of the project | look at those of the project |
| Users, settings, notifications, backups, audit log | yes | no | no |

An administrator adds members at the bottom of the page of a project. API tokens can do what their user can.

- A dashboard or alert rule belongs to a project when its name starts with the project's name and a colon, as those from
  `autodeploy.yaml` do. Others, also the built-in dashboards, are for administrators: they show every project.
- Everyone who is signed in sees the load of the server and the list of connected GitHub repositories.
- The logs and variables of an application may hold secrets, and a viewer reads the logs.

## Threats

| Threat | Mitigation |
|---|---|
| Someone claims a fresh install | one-time setup token printed by the installer |
| Password guessing | argon2id, per-account and per-IP limit stored in Postgres |
| Stolen database dump | session tokens stored hashed; variables, credentials and GitHub key encrypted |
| A member opens another project | one check for every endpoint, with the ids in its path; the answer is "not found" |
| Leaked API token | stored hashed, read-only option, expiry, last use shown; cannot create tokens or change users or passwords |
| CSRF | SameSite cookie and Origin check |
| Forged webhook, replay | HMAC-SHA256 in constant time, unique delivery id |
| Malicious Dockerfile | BuildKit container with limits and timeout, no platform network |
| Malicious app container | no socket, no privileges, `no-new-privileges`, memory, CPU and PID limits, own network |
| App reads another app's data | own Postgres role and database, Redis ACL + key prefix, RabbitMQ vhost, MySQL and MongoDB user with rights on its own database only |
| Secrets leak via PR | no previews for forks; a preview gets its template environment's variables, so use a staging environment as template |
| Secrets in image layers | runtime injection; build secrets use BuildKit secret mounts |
| Unnoticed changes | audit log of every change with user and address, without request bodies |
| Secrets in logs | masked in build and deployment logs, never returned by the API |

## Known limits

- Everybody who can deploy is trusted with the whole server: a container is not a wall against somebody who tries.

- Runtime variables are visible to root on the host via `docker inspect`.
- Redis has one keyspace: ACLs block access to others' keys, but memory is shared.
- Backups contain the encryption key next to the data it protects, readable by root only.
- The BuildKit container and Alloy (cAdvisor) run privileged.
- Until a panel domain is set, the panel is plain HTTP. Set the domain first on a public server.
- `/api/docs` opens without a login, but is an empty page: the description of the API needs a login or a token.

## Encryption key

`SECRET_KEY` in `platform.env` encrypts every stored secret (Fernet: AES-CBC + HMAC-SHA256). Losing it
makes them unrecoverable. Keep an offline copy. To rotate, prepend a new key, separated by a comma:
the first encrypts, all of them decrypt.
