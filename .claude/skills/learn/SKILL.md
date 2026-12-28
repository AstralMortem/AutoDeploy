---
name: learn
description: Persist business and architecture knowledge from an approved plan or shipped feature into .claude/knowledge/. Splits into a business entry (domain rules, scenarios, motivation) and a portable architecture entry (the reusable pattern, standalone). Cross-links the two and updates INDEX.md. Use after a plan is approved/shipped, at session end if substantive work landed, or when the user says "save this", "remember this", "/learn".
---

# Learn Skill

Take the durable knowledge from this session — what the system now does and how it's structured — and write it down so future sessions (in THIS project, or any project reusing the architecture entry) can pick it up cold. The knowledge base lives in `.claude/knowledge/`; `recall` reads what this skill writes.

## When to invoke

- A `plan-feature` plan was just approved, or a feature shipped this session (work landed, PR merged).
- The user said "save this", "remember this", "capture this", or `/learn`.
- At session end, if something substantive landed and hasn't been captured yet.

## When NOT to invoke

- In-flight work that hasn't settled.
- Ephemeral debugging state.
- A slug that already exists — update in place, don't duplicate (see Process step 2).

## What NOT to save

Don't persist anything in this list — it is noise the repo already carries:

- Code patterns trivially derivable from the current `src/` tree.
- Git history, who-changed-what — `git log`/`git blame` is authoritative.
- Debugging recipes or fix narratives — the fix is in the code; the commit message has the story.
- Ephemeral or in-progress state, current conversation context.
- "What we did this session" summaries — the diff is the record.

If a candidate falls in this list, **push back once**: ask the user what was *non-obvious* about it that's worth keeping. That non-obvious kernel — a rule, a motivation, a trade-off — is the part that belongs in the knowledge base; the mechanics don't. If they still want it, honor the request.

## Promotion to CLAUDE.md

`knowledge/` is **domain knowledge** (what this product does, which patterns it uses). `CLAUDE.md` is **repo-wide convention** (how every future Claude must behave here). If a rule applies to every future Claude in this repo — not just the feature you're capturing — suggest adding it to `CLAUDE.md` instead of a knowledge entry. Don't write to `CLAUDE.md` without confirmation.

## Two artifacts per feature

Every invocation produces (or updates) up to two files:

- **Business entry** → `.claude/knowledge/business/<slug>.md`. Carries Why, Business idea, Invariants, Scenarios. Project-specific — it depends on the product.
- **Architecture entry** → `.claude/knowledge/architecture/<slug>.md`. Carries the pattern, its rationale, a generic structural sketch, and trade-offs. **Written so it stands alone without the business context** — that is what makes it portable to another project.

If the feature reuses an existing architecture pattern wholesale and introduces no new one, skip writing a new architecture entry — just add the new business slug to the existing pattern's `related:` and Cross-references.

### The portability contract (architecture entries)

An architecture entry must read correctly with zero knowledge of this product. Use **generic role names in the Structure** — `Entity`, `Service`, `Repository`, `Handler` — never this project's aggregate names. Keep every project-specific detail (real file paths, real type names) confined to the single `Where this lives in the project` section, which readers in another repo will skip.

## Frontmatter (both types)

```yaml
---
name: <kebab-slug>
type: business | architecture
status: draft | current
description: <one-line, load-bearing — recall scores relevance off this; be specific>
related: ["business/<slug>", "architecture/<slug>", ...]
---
```

`status` is exactly `draft | current`. `current` means landed/shipped — the knowledge reflects what the code actually does. `draft` means captured from an approved-but-unshipped plan. There is no `approved`/`shipped` state; use `current` once it lands.

## Business entry body

```markdown
# <Title>

## Why
<Problem this solves. Who benefits.>

## Business idea
<Domain story in prose.>

## Invariants
- <Rule that must always hold.>

## Scenarios (Given/When/Then)
- **<name>**
  - Given …
  - When …
  - Then …

## Architecture patterns this exercises
- [[architecture/<slug>]] — why this pattern fits here.

## History
- <YYYY-MM-DD>: Captured from `.claude/plans/<slug>.md` (status: current).
```

## Architecture entry body

```markdown
# <Pattern name>

## What it is
<One paragraph: the pattern's shape, the problem it solves, the trade-off it accepts.>

## When to use
- <Trigger.>

## When NOT to use
- <Counter-trigger. recall scans this section for conflicts — make the clauses crisp.>

## Structure
<Code sketch or file layout, just enough to seed an implementation. GENERIC names
only — Entity, Service, Handler — so the pattern transfers to another project.>

## Trade-offs
- **Pro:** …
- **Con:** …

## Where this lives in the project
<Concrete file paths in THIS repo. The ONLY project-specific section — readers in
other projects skip it.>

## Cross-references
- [[business/<slug>]] — example use case.

## History
- <YYYY-MM-DD>: Captured. Source: `.claude/plans/<slug>.md`.
```

## Body discipline

Whichever template you fill:

- **One idea per file.** If a note is trying to document two patterns or two aggregates, split it.
- **Lead with the point.** No preamble — the first line of each section says the thing.
- **Keep bodies tight.** Every section earns its place; cut anything derivable from the code.
- For any **rule-like** note (an invariant, a convention, a constraint), give the reader **Why:** (the reason behind the rule, so future-you can judge edge cases instead of cargo-culting it) and **How to apply:** (the concrete trigger — when and where it kicks in).

## Process

1. **Locate the source.** Prefer a plan file under `.claude/plans/<slug>.md` — the `plan-feature` skill writes there, so a just-approved plan is the normal input. If there is no plan file, accept a **PR** (read its description and diff) or an **inline summary** the user provides. If none of those exist, ask the user to point at the source artifact before writing.

2. **Check INDEX for an existing slug.** Read `.claude/knowledge/INDEX.md`.
   - If an entry already exists for this slug and its body is unchanged, skip and report.
   - If it needs updating, **edit in place** and bump `History` with today's date.
   - **Never create `<slug>-2.md`** — the slug is the entry's stable identity.

3. **Write the business entry and the architecture entry** to their paths, filling the templates. Honor the portability contract for the architecture entry.

4. **Update `.claude/knowledge/INDEX.md`** — one new line per new entry in the matching section:
   ```
   - [Title](business/<slug>.md) — one-line hook
   ```
   Keep the INDEX under ~200 lines and sorted by topic, not date; factor by topic if it grows.

5. **Cross-link.** Set `related:` in both frontmatters and add `[[business/<slug>]]` / `[[architecture/<slug>]]` markers in the bodies.

6. **Mark the source.** If the source was a plan file, set its frontmatter `status: current` and add a footer line: `Persisted via /learn on <YYYY-MM-DD> → business/<slug>.md, architecture/<slug>.md`.

7. **Report** what was written, grouped by type, in one short block. Mention any skips.

## Report format

```
Saved knowledge:

Business:
- [Title](business/<slug>.md) — gist

Architecture:
- [Pattern](architecture/<slug>.md) — gist

INDEX updated: 2 new entries.
Plan `.claude/plans/<slug>.md` marked current.
```
