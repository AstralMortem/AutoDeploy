---
name: plan-feature
description: Produce a feature plan capturing the business idea, invariants, Given/When/Then scenarios (which become the first failing tests), and the clean-architecture/CQRS implementation approach. Use FIRST for any non-trivial new work — features, behavior changes, new domain rules. Skip for typos, one-line fixes, or mechanical refactors.
---

# Planning a feature in this repo

The first move on any non-trivial change here. It forces the session to start from
the business, not the code: what is the user actually trying to do, what must
always be true, which scenarios exercise the rules. The output drives **both** the
implementation and the TDD step that follows — the Given/When/Then scenarios in the
plan **become the failing tests you write first**, inside-out through this repo's
four layers of the owning module (`src/<module>/domain` → `application` →
`infrastructure` → `presentation`).

## When to invoke

- The user is starting a new feature, changing existing behavior, adding or
  changing a domain rule, or sketching a system change.
- The user says "plan", "design", "scope", "think about", "figure out how to", or
  similar for a non-trivial change.
- You're about to write more than ~20 lines of new code that crosses any layer
  boundary (a new aggregate slice always qualifies — see `clean-backend`).

## When to skip

- Typo or copy fix.
- A single-line or single-file bug fix where the root cause is already understood.
- Mechanical refactor (rename, file move, type-only change) that doesn't change
  behavior.
- The user explicitly says "skip planning, just do X".

If you're unsure whether the task qualifies, **ask once**: *"Is this a quick fix,
or a new behavior worth planning?"* — then proceed accordingly. Don't plan a typo;
don't code a feature blind.

## Process

1. **Call `recall` first.** Pass the topic/domain in plain English. Read what comes
   back: relevant existing business entries, architecture patterns to reuse, and
   any flagged conflicts. If `recall` surfaces a conflict between what the user
   wants and an existing invariant, raise it with the user **before** drafting.

2. **Gather missing business context.** If the request leaves business intent
   ambiguous (who does this serve, what problem does it solve, what must always be
   true), ask 1–3 targeted questions via `AskUserQuestion`. Do not invent answers.
   Skip questions you can already answer from `recall` results.

3. **Draft the plan to `.claude/plans/<kebab-slug>.md`** using the structure below.
   `<kebab-slug>` is derived from the feature name. **Idempotent:** if a plan file
   already exists for this feature, read it and edit in place — never create
   `<slug>-2.md`.

4. **Walk the user through the plan and request approval** via `ExitPlanMode` (if
   you're in plan mode) or a direct ask. The plan should be tight enough to scan in
   a minute but explicit on invariants and scenarios.

5. **After approval**, remind the user in one short sentence that:
   - Implementation follows the plan's TDD steps inside-out, writing tests for the
     Given/When/Then scenarios first (see `cqrs-fastapi-pytest`, then
     `clean-backend` for the production code).
   - When the work ships, run `/learn` to persist the business + architecture
     knowledge.
   - If a backend change has a UI surface, run `/handover-frontend` before closing
     out.

## Required plan structure

```markdown
---
title: <Feature name>
slug: <kebab-slug>
status: draft
related-business: [<existing business slugs you consulted>]
related-architecture: [<existing architecture slugs you consulted>]
---

# <Feature name>

## Why
<Problem this solves. Intended outcome. Who benefits. 2–5 sentences.>

## Business idea
<The domain story in prose. What the system does, from the actor's point of view,
once this feature is in place. 1–2 paragraphs.>

## Invariants
- <Rule that must always hold.>
- <Another rule.>
<Be specific. "Email is unique per user" beats "data is consistent". A value that
must be tunable is config, not a magic number — see the constants-should-be-config
convention.>

## Business scenarios (Given/When/Then)
These ARE the test cases. The implementation step writes failing tests for these
first.

- **Scenario:** <short name>
  - Given <starting state>
  - When <actor action>
  - Then <observable outcome>

<Repeat for every meaningful path: happy path, edge cases, every error path —
not-found, forbidden, conflict, domain-rule violation.>

## Cross-cutting concerns
<Auth, permissions, audit, observability, rate-limiting, idempotency — only the
ones that apply. Skip the section if none.>

## Architecture approach
<Which patterns from .claude/knowledge/architecture/ are reused (link them:
[[architecture/<slug>]]). Which of this repo's conventions apply: a new entity vs a
cross-aggregate handler, a new I-prefixed port + infra impl, the Unit of Work
commit-once boundary, a new DomainError/ApplicationError subclass that must be
mapped in the module's presentation/errors.py. A brand-new module (not just a
new aggregate in `users`) also needs `src/main.py`, `src/migrations/env.py` and
the import-linter contracts updated. Name any new pattern so /learn has a
slug to file it under.>

## Implementation steps (inside-out, TDD)
1. **Domain** (`src/<module>/domain`) — entities, value objects, enums, invariants; new
   DomainError subclasses + codes.
2. **Application** (`src/<module>/application`) — commands/queries + result DTOs, handlers
   (CQRS), the module's UoW port; new ApplicationError subclasses + codes.
3. **Infrastructure** (`src/<module>/infrastructure`) — ORM models, SQLAlchemy
   repositories, service impls, **alembic migration** (`src/migrations/versions`),
   config sub-objects in `src/shared/infrastructure/config.py` + `env.example`.
4. **Presentation** (`src/<module>/presentation`) — endpoints/schemas with
   to_dto/from_dto; **map every new error code in the module's `errors.py`**.

At each step: write failing tests from the scenarios above (`uv run pytest`) →
implement the minimum → green → move on.

## Open questions
- <Anything the user must decide before implementation can proceed.>

## After approval
- Run `/learn` once the feature ships to persist business + architecture knowledge.
- Run `/handover-frontend` if a UI surface is downstream.
```

Sections that don't apply may be omitted (e.g. no cross-cutting concerns for a
small isolated rule), but **Why / Business idea / Invariants / Business scenarios /
Architecture approach / Implementation steps** are always required.

## Idempotency and edits

- If a plan file exists with the same `slug`, read it first, then edit in place —
  don't create a duplicate.
- If the user changes their mind mid-planning, update the existing plan; don't
  accumulate stale drafts.
- Flip `status: draft` → `status: shipped` when the feature lands (that's the
  signal for `/learn`).
