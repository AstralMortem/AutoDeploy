# AutoDeploy

Read `docs/scope.md` first: it holds the scope, what is out of it, and what was never tried on a real server. How it is built is in
`docs/architecture.md`, and why in `docs/adr.md`. Re-read them whenever context is missing, and update them, and the guide of the
feature, when a phase lands.

- One branch per phase (`phase/N-name`), merged into `main` with `--no-ff`.
- Only the worker touches the Docker socket. The API enqueues jobs; it never calls Docker.
- UI components come from Nuxt UI v4 only.
- The observability stack is in `observability/`; `make observability` checks it. `../logging` is the old separate
  repository it came from: never edit that from here.
