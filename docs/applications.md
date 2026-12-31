# Applications

An application is one container. **New application** on the page of a project creates one; **Deploy** starts it.

## Source

| Source | For | Deploy on push |
|---|---|---|
| **GitHub** | public and private repositories of the connected [GitHub App](github.md) | yes |
| **Git URL** | any public repository over `https://`. No passwords in the address | no |
| **Image** | a ready image, such as `nginx:alpine` or `ghcr.io/owner/app:1.2`. It must be public: there is no place for registry passwords | no |

## Build

For the sources GitHub and Git URL.

**Dockerfile.** Set the build context (a folder in the repository, `.` by default) and the path of the Dockerfile inside
that folder.

**Static site.** For websites without a Dockerfile. AutoDeploy runs your build command in Node.js 24, for example
`npm ci && npm run build`, and serves the output folder (`dist` by default) with nginx on port 80. pnpm and Yarn work
through Corepack. Without a build command the folder is served as it is. Unknown paths answer with `index.html`, so
single-page applications work.

**Automatic.** For repositories without a Dockerfile. [Railpack](https://railpack.com) detects the language (Node.js, Python, Go, PHP,
Ruby, Java, Rust and others), installs the dependencies and finds the start command. Set the **port**; the application has to listen on
the variable `PORT`. If it finds no start command, set one here. For other changes put a `railpack.json` into the build context,
or set [its variables](https://railpack.com/config/environment-variables), such as `RAILPACK_BUILD_CMD`, and tick **Build**. The
images are larger than those of a good Dockerfile, and the first build downloads some hundred MB.

Builds run one after another in a separate container with [limits](configuration.md#builds): 2 GB of memory, 2 CPUs and 30
minutes by default. A Dockerfile can read variables marked **Build**: see [Variables](variables.md#while-building). The build
command of a static site cannot.

### Monorepos

Make one application for each part, from the same repository. **Only when these paths change** takes globs from the root of
the repository, such as `apps/api/**`. A push that changes none of them does not deploy the application.

## Port and health check

| Port | Health check path | A new version is healthy when |
|---|---|---|
| set | set | the path answers with a status below 400 |
| set | empty | the port opens |
| empty | not possible | the container stays up for 10 seconds |

- The application must listen on `0.0.0.0`, not on `127.0.0.1`. It also gets the port as the variable `PORT`.
- Without a port it is a background worker: it gets no domain.
- If it is not healthy within the **health timeout** (60 seconds by default), the deployment fails.

## Start command

Runs in a shell instead of the command of the image. Use it to run the same image as a worker:
`celery -A app.worker worker`. Leave it empty to keep the command of the image.

## Limits

512 MB of memory and 1 CPU by default. A container above its memory limit is killed and started again. There is no swap.
A container can have 512 processes.

## Volumes

A container loses its files with every deployment. Folders that must stay need a volume: a name, and the path in the
container.

- Volumes need the deployment strategy **Recreate**, because two containers must not write to the same files. The
  application is down for a moment during each deployment.
- Volumes are part of [backups](backups.md). They are copied while the application runs.
- Deleting an application keeps its volumes, unless you choose otherwise.

## Start, stop, restart

The menu next to **Deploy**. A stopped application stays stopped, also after a restart of the server, until you start or
deploy it. A container that crashes is started again by Docker, and an [alert](alerts.md) is raised.

## Logs

**Logs** shows the output of the container that runs now: write to stdout, not to files. Docker keeps 3 files of
10 MB for each container. History and search need the [observability stack](observability.md).

## Metrics port

If the application serves Prometheus metrics, enter the port, and the path if it is not `/metrics`. See
[Observability](observability.md#what-an-application-gets).
