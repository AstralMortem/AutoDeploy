# Deployments

## Start one

| How | What is deployed |
|---|---|
| **Deploy** | the newest commit of the branch, or the image |
| **Deploy > Deploy a specific version** | a branch, a tag or a full commit id. The settings of the application do not change |
| Push to GitHub | the pushed commit, if **Deploy on push** is on and the paths match |
| Pull request | a [preview](github.md#previews-of-pull-requests) |
| **Roll back to this** | an earlier version, see below |
| API | [an example for CI](api.md#deploy-from-ci) |

Only one deployment of an application runs at a time. A new one cancels those that still wait, since only the newest
version is worth building.

## What happens

```mermaid
flowchart LR
  Q[queued] --> C[cloning] --> B[building] --> D[deploying] --> H[health check] --> A[active]
  Q -->|image or rollback| D
```

| Status | Meaning |
|---|---|
| queued | waits for the worker, or for another build |
| cloning, building | gets the commit and builds the image. Skipped for ready images |
| deploying | starts the container |
| health check | waits until the new container [is healthy](applications.md#port-and-health-check) |
| active | live |
| failed | the reason is above the log. The version before it keeps running |
| cancelled | stopped by somebody, or replaced by a newer one while it waited |
| superseded | was live until a newer deployment replaced it |
| rolled back | was live until somebody rolled back |

## Strategy

- **Rolling** (default): start the new container, check its health, move the traffic, stop the old one. If the check fails, the
  old container never stopped. Without downtime only if the application has an HTTP health check path.
- **Recreate**: stop the old container, then start the new one. If it fails, the old one is started again. Needed for
  applications with volumes, and has downtime.

While a rolling deployment runs, the name of the application leads to both containers. Calls between applications can
reach the new one a moment before it is ready. Traffic from the internet cannot.

## Roll back

**Deployments > Roll back to this** runs the image of an earlier deployment again. It takes the settings and variables of
that time, but the current passwords of databases. Any deployment that was live before can be chosen. Of the images built
here the last five of an application are kept; for an older version, deploy its commit again.

The database is not rolled back. If the newer version changed its tables, check that the old one can work with them.

The variables in the panel stay as they are, so the next normal deployment uses them again.

## Logs of deployments

The log is shown live, and kept for 30 days. Values of secret variables are masked if they have at least 6 characters.
At most 20,000 lines are stored.
