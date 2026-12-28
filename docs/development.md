# Develop AutoDeploy

Needs Docker, [uv](https://docs.astral.sh/uv/), Node.js 24 and pnpm 12.

```bash
(cd apps/web && pnpm install)
make -j check       # backend: tests, formatting, types, module boundaries. Starts its own test databases in Docker
make observability  # configuration of the observability stack
make scripts        # the scripts in scripts/
make -j web-check   # frontend: lint and types
make migration m="add things"   # after changing a database model
```

To see a change in the panel, run the `docker compose` command from [Try it on your computer](local.md) again.

| Path | Contains |
|---|---|
| `apps/api` | API and worker: Python, FastAPI, SQLAlchemy |
| `apps/web` | Panel: Nuxt 4, Nuxt UI |
| `scripts` | install, upgrade, backup, restore, uninstall |
| `observability` | Loki, Prometheus, Tempo, Pyroscope and Alloy: configuration |

How the code is divided is in [Architecture](architecture.md), and why in [Decisions](adr.md).

## This documentation

The pages are the Markdown files in `docs`, and `mkdocs.yml` has the menu. They are written to be read on GitHub too, so link
to other pages as `page.md#heading`.

```bash
make docs         # build into site/, fails on a broken link
make docs-serve   # http://127.0.0.1:8001, follows your changes
```

To publish, run the workflow **Documentation** by hand: on GitHub, **Actions > Documentation > Run workflow**. It needs
**Settings > Pages > Source: GitHub Actions** once.
