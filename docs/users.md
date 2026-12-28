# Users and access

## Roles

**Settings > Users** adds people with an e-mail and a password; no invitation is sent, so tell them both. They change the password
under **Account**.

| Role | Can |
|---|---|
| Administrator | everything: all projects, users, settings, backups, monitoring |
| Member | only the projects they are added to |

There is always at least one administrator. The complete table is in [Security](security.md#permissions).

> **Warning:** Whoever can deploy can run containers on this server. Give administrator or editor access only to people you would give a shell.

## Members of a project

At the bottom of the page of a project, an administrator adds members:

- **Viewer** looks only, also at logs and at variables that are not secret.
- **Editor** changes and deploys applications, services, variables and domains.

Members cannot create or delete projects.

## API tokens

**Account > API tokens** makes tokens for scripts, CI and AI assistants. A token can do what its user can, or only read. See
[API](api.md#tokens).

## Sessions

A login lasts 30 days. Changing your password signs you out everywhere else, but does not end API tokens. After 10 failed logins to
one account, or 50 from one address, that account or address has to wait up to 15 minutes.

## Audit log

**Activity > Audit log**, for administrators: who changed what, when, and from which address, with the name of the API token
if one was used. It is kept for a year. Contents of requests are not recorded.
