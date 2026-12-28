---
name: review-branch
description: Thoroughly review a feature branch against a base branch and produce a severity-ranked review doc in docs/reviews/. Understands the system first, then runs ruff/mypy/pytest and empirically verifies suspected bugs by executing the branch's code in a git worktree — never reports a runtime bug from diff-reading alone. Use for "review branch X", "review this PR", or before merging.
---

# Branch Review Skill

Review a feature branch the way a senior engineer would before approving a merge:
understand the system the diff lands in, hunt for the bugs green CI hides, **prove**
every critical finding by executing the branch's code, and write a review doc that
stands alone.

The core lesson baked into this skill: a fully green suite (`uv run pytest` + `uv
run ruff check` + `uv run mypy src`) routinely coexists with a feature that is
**broken end-to-end at runtime** — unit tests with in-memory fakes never exercise
wiring, serialization, or schema boundaries. Diff-reading finds candidates; only
execution in a worktree confirms them.

## Inputs

- **Feature branch** (ask if ambiguous; `git branch -a | grep -i <hint>` for remote
  branches).
- **Base branch** — default `main` unless told otherwise.
- **Ticket/slug** — extract a ticket id or slug from the branch name (e.g.
  `feature/PROJ-26/profile` → `proj-26-profile`, `feat/draft-timer` →
  `draft-timer`); fall back to a short kebab slug of what the branch does.
- Output path: `docs/reviews/<YYYY-MM-DD>-<slug>-review.md`.

## Step 1 — Scope the diff

```bash
git fetch --all --quiet
git log --oneline <base>..origin/<branch>        # commit story
git merge-base <base> origin/<branch>            # confirm the base
git diff --stat <base>...origin/<branch>         # three dots: changes on the branch only
git diff <base>...origin/<branch> > scratchpad/review.diff
```

Read the **entire** diff. Note every new endpoint, handler, entity, value object,
port Protocol, config field, dependency, and renamed column as you go.

## Step 2 — Understand the system FIRST (before judging anything)

The diff only shows what changed; most real bugs live at the **seam** between
changed and unchanged code. For each seam the diff touches, read the unchanged side
**on the branch** (`git show origin/<branch>:<path>`):

- **Exception handling**: the exception→status maps — shared in
  `src/shared/presentation/http/exceptions.py`, per module in
  `src/<module>/presentation/errors.py`, registered in `src/main.py` (see the mandatory audit in Step 3a — every
  review runs it, exception-related diff or not).
- **Serialization boundaries**: cache/queue serializers, response-schema base
  classes (pydantic `from_attributes`, etc.). What types survive a round-trip?
- **DI wiring and lifespans**: are new dependencies actually constructible at
  runtime? (`src/shared/presentation/http/wiring.py`, the module's `providers.py`,
  `lifespan.py`, `src/shared/infrastructure/container.py` — is `app.state` populated, is config
  present, is a lifespan block commented out?)
- **Config vs env templates**: new settings vs the env templates (see the mandatory
  audit in Step 3b); required-but-unset fields; what happens when an optional
  `src/shared/infrastructure/config.py` sub-block is absent
  (`scripts/check_env_example.py` must still pass).
- **Migrations vs ORM**: does every model change (especially **renamed/added
  columns**) have a matching handwritten migration? Grep the alembic
  `versions/` dir for the column name.
- **Port Protocols**: the I-prefixed Protocols the new code implements, and the
  existing conventions it should match (`SA<X>Repository` subclassing, service impls
  subclassing their `I<Name>`, UoW registration).

## Step 3 — Verify empirically (the non-negotiable step)

Never report a "this will crash at runtime" finding on diff-reading alone —
reproduce it. And never trust green tests as evidence of a working feature.

1. **Worktree, not checkout**: `git worktree add <scratchpad>/review-wt
   origin/<branch>` — never disturb the user's working tree. Copy `.env` /
   `.env.test` in if the suite needs them.
2. Run the branch's own gates: `uv run pytest`, `uv run ruff check`, `uv run mypy
   src`. Record exact results (counts, clean/dirty). Note any loosened gates (e.g.
   `disable_error_code` in mypy config) — "clean" may mean less than it looks.
3. For every suspected runtime bug, write a **minimal reproduction script** in the
   scratchpad that imports the branch's real code and exercises the exact boundary,
   run via `PYTHONPATH=<worktree>/src uv run python repro.py`:
   - endpoint response mapping: `ResponseSchema.from_dto(handler_result_dto)` (or
     `.model_validate(...)`) against the real result DTO.
   - cache/queue round-trips: `deserialize(serialize(value))` through the *real*
     serializers, then feed the result to the consuming code.
   - value-object construction from round-tripped/raw input.
4. Paste the reproduction output into the review doc's appendix. A confirmed finding
   says "reproduced"; an unconfirmed one is downgraded and labeled **suspected**.
5. Clean up: `git worktree remove --force <path> && git worktree prune`.

## Step 3a — New-exception mapping audit (MANDATORY, every review)

This check runs on **every** review, not only when something looks suspicious — an
unmapped exception is invisible in a green suite and surfaces as a 500 in
production. It is one of the highest-yield findings this repo produces.

1. **Enumerate** every exception class the branch adds or re-parents:
   `grep -n '^+class ' scratchpad/review.diff | grep -iE
   'exception|error|expired|failed|notfound|invalid|denied|exceeded'` — then
   double-check the `src/*/domain/exceptions.py` and `src/*/application/exceptions.py`
   diffs by eye (greps miss creative names).
2. **Classify reachability**: for each, find the raise sites. *User-reachable* =
   raisable by request input or normal user flows (bad field value, expired TTL,
   foreign-owned resource). *Internal* = infrastructure faults where 500 is correct.
3. **Verify the mapping empirically** — never by eye. Run the project's central map
   through the branch's code in the worktree. This repo maps error-code enum
   members (shared `DomainErrorCode`/`ApplicationErrorCode` + each module's own)
   to HTTP statuses in the shared map and the module `errors.py` maps, and an
   **unmapped code trips the guard in `create_app()` that stops the app from booting** — so an unmapped new code is either a
   boot failure or (if the guard is bypassed) a silent 500. Reproduce the resolved
   status for each new code. The correct fix idiom here is usually **subclassing a
   mapped marker class** (the `ValidationError`/`Conflict`/`NotFound`/`Unauthorized`
   /`Forbidden`/`UnprocessableEntity` families) rather than inventing an unmapped
   leaf — check which the project prefers.
4. **Raise it for attention — always.** The audit's result is a required part of the
   review output:
   - Any user-reachable exception resolving to 500 (or tripping the boot guard) is a
     **High** finding, listed with its raise site and the concrete user flow that
     triggers it.
   - If everything maps correctly, say so explicitly under "Verification performed"
     ("exception-mapping audit: N new exceptions, all correctly mapped — table in
     appendix"). Silence is not a pass.
   - Put the full `code → status` table in the appendix either way.

## Step 3b — Config/env-template audit (MANDATORY, every review)

Every new or changed config variable must be reflected in the env templates, or the
next fresh clone / CI run / deployment breaks in a way no test catches. Run this on
every review:

1. **Enumerate** every config change on the branch: new `Field(alias=...)` entries,
   new nested config groups in `src/shared/infrastructure/config.py`, **renamed aliases** (a
   rename is both an addition *and* a removal), and defaults that were added or
   dropped.
2. **Cross-check every env template**, not just one: the committed `env.example`
   (backend root; `PYTHONPATH=src uv run python scripts/check_env_example.py`
   proves it matches `Config`) and any compose files that inline env. Each
   new/renamed variable must appear in all of them with a placeholder or safe local
   default; stale names must be gone.
3. **Check requiredness empirically**: for each field that lost a default or is
   new-and-required, construct `Config` in the worktree with a pre-branch
   environment (new vars unset) and record whether it fails at startup. A boot
   failure means every consumer of `Config` (app, celery workers, alembic) is
   blocked on a deploy-time env update.
4. **Raise it for attention — always**:
   - A new required variable missing from any template, or a required-at-boot change
     that breaks existing deployments, is at least a **Medium** finding — call out
     the deployment gate explicitly ("prod/stage env must add X before deploy").
   - A template value that is unsafe if copied verbatim to prod (real credentials,
     live-looking tokens, prod-affecting toggles left uncommented) is a **High**
     finding — templates get copy-pasted.
   - If templates are fully in sync, say so under "Verification performed" ("config
     audit: N new vars, all templated, no boot-blocking changes"). Silence is not a
     pass.

## Step 4 — Checklist of known failure classes

Work through each explicitly; these are the bugs green CI hides:

1. **Schema ↔ DTO type mismatch** — value objects in the result DTO vs primitives in
   the response schema (pydantic does not unwrap dataclasses); nullable DTO field vs
   non-nullable schema field.
2. **Serializer type erosion** — UUID/Decimal/date stored in cache come back as
   `str`; the consumer re-constructs a strict value object from it and raises. Fakes
   that store objects verbatim mask this.
3. **Missing migration** for any ORM change; column renames silently break
   *existing* flows, not just the new feature.
4. **Unmapped exceptions** — every new user-reachable code needs a row in the
   central map or a mapped parent class. Covered by the mandatory Step 3a audit —
   do not skip it even if this item "looks fine".
5. **Unconstructible dependencies** — a DI factory/provider raises when config is
   absent or a lifespan is disabled; an unrelated endpoint now hard-requires a new
   service.
6. **Security surface** — unvalidated user input reaching storage keys/URLs/MIME
   types; unbounded sizes; missing `extra="forbid"` on request schemas; ownership
   checks (and that failure paths don't leak or consume another user's state).
7. **Constants that should be config** — hardcoded timeouts/TTLs/limits that can
   drift apart, placeholder values shipped without a TODO/ticket (the
   constants-should-be-config convention).
8. **Env-template drift** — new required env vars not templated. Covered by the
   mandatory Step 3b audit — run it even when the diff already touches the templates
   (partial updates and renamed leftovers are the common failure).
9. **Convention/layer violations** — imports across layers or modules
   (`fastapi`/`sqlalchemy`/`jwt`/`celery` under any `domain/` or `application/`;
   one module importing another's infrastructure — run `PYTHONPATH=src uv run
   lint-imports`), CPU-bound work (bcrypt, parsing) on the event loop instead of
   `asyncio.to_thread`, missing type annotations, dead code shipped early,
   per-call client construction where a container singleton is the convention.
10. **Test-coverage shape** — are there endpoint-level tests, or does coverage stop
    at handlers with fakes? Say so explicitly; it predicts exactly the bug classes
    above.

## Step 5 — Write the review document

Target: `docs/reviews/<YYYY-MM-DD>-<slug>-review.md` (create `docs/reviews/` if
missing). Structure:

1. **Header**: date, branch + head SHA, base + merge-base SHA, diff size, and a
   one-line **verdict** (⛔ do not merge / ⚠️ merge after fixes / ✅ good to merge)
   with the single most important reason.
2. **What the branch does** — short table or list of the feature pieces; acknowledge
   the design where it's sound.
3. **Verification performed** — what you ran and reproduced (gates + both mandatory
   audits + repro scripts), so the reader can trust the findings.
4. **Findings by severity** — Critical (feature/regression broken at runtime) / High
   (security, unmapped errors, blocked deployments) / Medium (config, conventions,
   drift) / Low (style, nits). Each finding: `file:line` on the branch, what breaks,
   the concrete failure ("every GET /me returns 500"), and a suggested fix. When a
   bug slipped past tests, name the root cause (e.g. "no endpoint-level tests").
5. **What's good** — genuine positives; a review that's only negatives loses the
   author.
6. **Recommended merge gate** — the numbered, minimal list of items that must land
   before merge.
7. **Appendix** — raw reproduction output, the `code → status` table, and gate
   results (test counts, ruff/mypy status).

## Tone rules

- Severity honesty both ways: don't inflate nits, and don't soften "this 500s on
  every request" into "consider improving".
- Every critical claim is either **reproduced** (say so, show output) or explicitly
  marked **suspected**.
- Suggest fixes in the project's own idiom (cite the repo convention being violated;
  `clean-backend` is the reference).
- Findings reference `file:line` on the branch.

## After the review

- Report the verdict and critical findings in your final message — don't make the
  user open the doc to learn the branch is broken.
- If the user then asks to fix the findings, that's new work: branch from the
  feature branch, fix in merge-gate order, and re-run the reproduction scripts as
  regression checks.
