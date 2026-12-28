# Security model

The operator is trusted. Repository code, Dockerfiles, app containers and the internet are not.
Anyone allowed to deploy can run containers on the server, so give accounts only to people you
would give a shell.

| Threat | Mitigation |
|---|---|
| Someone claims a fresh install | one-time setup token printed by the installer |
| Password guessing | argon2id, per-account and per-IP limit stored in Postgres |
| Stolen database dump | session tokens stored hashed; variables, credentials and GitHub key encrypted |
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

- Runtime variables are visible to root on the host via `docker inspect`.
- Redis has one keyspace: ACLs block access to others' keys, but memory is shared.
- Backups contain the encryption key next to the data it protects, readable by root only.
- The BuildKit container and Alloy (cAdvisor) run privileged.
- Until a platform domain is set, the panel is plain HTTP. Set the domain first on a public server.

## Encryption key

`SECRET_KEY` in `platform.env` encrypts every stored secret (Fernet: AES-CBC + HMAC-SHA256). Losing it
makes them unrecoverable. Keep an offline copy. To rotate, prepend a new key, separated by a comma:
the first encrypts, all of them decrypt.
