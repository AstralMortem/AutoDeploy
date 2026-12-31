# Develop AutoDeploy

Needs Docker, [uv](https://docs.astral.sh/uv/), Node.js 24 and pnpm 12.

```bash
(cd apps/web && pnpm install)
make -j check       # backend: tests, formatting, types, module boundaries. Starts its own test databases in Docker
make observability  # configuration of the observability stack
make scripts        # the scripts in scripts/
make -j web-check   # frontend: lint, types and tests
make migration m="add things"   # after changing a database model
```

To see a change in the panel, run the `docker compose` command from [Try it on your computer](local.md) again.

| Path | Contains |
|---|---|
| `apps/api` | API and worker: Python, FastAPI, SQLAlchemy |
| `apps/web` | Panel: Nuxt 4, Nuxt UI |
| `scripts` | install, upgrade, backup, restore, uninstall |
| `observability` | Loki, Prometheus, Tempo, Pyroscope and Alloy: configuration |

How the code is divided is in [Architecture](architecture.md), and why in [Decisions](adr.md). Read [Scope](scope.md) before you add a
feature.

`make check` starts containers named `ad-test-*` and leaves them running, so that the next run is quick. Remove them with
`docker rm -f $(docker ps -aq --filter name=^ad-test-)`.

## Branches

One branch for each piece of work, merged into `main` with `--no-ff`. The checks above also run on GitHub for pull requests and `main`.

## Rules

- Only the worker touches Docker. The API adds a job to the queue. `make boundaries` checks it.
- Components in the panel come from Nuxt UI v4 only.
- Migrations only go forward. To go back, restore a backup.
- Text in the panel and in errors is short and says what to do.

## Add an endpoint

1. A command or query and its handler in `core/application`, a provider in `presentation/providers.py`.
2. The endpoint in `presentation/endpoints.py`, with `summary=`, a docstring, and `responses=errors({409: "..."})` for the errors that
   only it has. Errors of the login, the access check and the validation are added by themselves.
3. Fields of schemas get a `description` when the name does not say everything: units, what null means, secrets that are never returned.
4. A new kind of id in the path has to be known in `autodeploy/access.py`. Without it the API does not start.

All of this shows up in [`/api/docs`](api.md#try-it-out). With one of the `TAGS` in `autodeploy/mcp.py` the endpoint is also a tool for AI assistants, so
keep the texts short: they fill the context of the assistant. The name of the function is the name of the tool, so do not rename it.

## Make a release

```bash
git tag v1.2.0 && git push origin v1.2.0
```

The workflow **Release** builds the images for x86-64 and arm64 and puts them into the GitHub registry. The installer offers the highest
version without a suffix, so `v1.3.0-rc1` reaches only those who ask for it. After the very first release make both packages public:
**Packages > api > Package settings > Change visibility**, and the same for `worker`. Until then servers build the images themselves.

## This documentation

The pages are the Markdown files in `docs`, and `mkdocs.yml` has the menu. They are written to be read on GitHub too, so link
to other pages as `page.md#heading`.

```bash
make docs         # build into site/, fails on a broken link
make docs-serve   # http://127.0.0.1:8001, follows your changes
```

To publish, run the workflow **Documentation** by hand: on GitHub, **Actions > Documentation > Run workflow**. It needs
**Settings > Pages > Source: GitHub Actions** once.
