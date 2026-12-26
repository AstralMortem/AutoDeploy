# AutoDeploy

Read `docs/PLAN.md` first: it holds the scope, the decisions that changed the original plan, and the
progress log. Re-read it whenever context is missing, and update its progress table when a phase lands.

- One branch per phase (`phase/N-name`), merged into `main` with `--no-ff`.
- Only the worker touches the Docker socket. The API enqueues jobs; it never calls Docker.
- UI components come from Nuxt UI v4 only.
- `../logging` is a local clone of the observability repo. Integrate with it, never edit it from here.
