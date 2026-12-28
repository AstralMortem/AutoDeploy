---
name: recall
description: Query the project knowledge base in .claude/knowledge/. Surfaces relevant business and architecture entries and flags conflicts with proposed work. Use at the start of planning, before settling on an approach, when touching an unfamiliar domain area, or when the user asks "what do we know about X?".
---

# Recall Skill

Look up what THIS project already knows about a topic before deciding how to extend it. Two outputs: (1) a short summary of the relevant entries so you can plan and write with context, and (2) **conflict warnings** when the proposed work would contradict an existing invariant or pattern.

The knowledge base lives in `.claude/knowledge/`, split into `business/` (domain rules, scenarios, motivation) and `architecture/` (portable, reusable patterns). The `learn` skill writes it; this skill reads it.

## When to invoke

- At the start of `plan-feature` — every plan should open with a recall pass so it is grounded in what already exists.
- Before choosing an approach for any non-trivial change.
- When touching a domain area you haven't worked in this session.
- When the user asks "what do we have on X?", "any prior decisions about Y?", or `/recall`.

## Inputs

One of:
- `--query "<free text>"` — natural-language topic (e.g. `"user signup flow"`, `"how do we handle token refresh"`).
- `--topic <slug>` — fetch a specific entry by slug (e.g. `business/user-signup`).
- `--against "<proposed change>"` — additionally run a conflict pass against the proposed change.

If invoked with no input, ask the user what to look up.

## Process

1. **Read `.claude/knowledge/INDEX.md`.** If it doesn't exist or is empty (only the scaffold header and example lines), return: *"No knowledge captured yet."* and stop.

2. **Score candidates.** For each indexed entry, compute relevance from (a) the one-line hook in the INDEX and (b) the entry's own frontmatter `description` once you read it. Match against the query. Pick the top ~5 (or fewer if the INDEX is short).

3. **Read the top matches in full.** Use `Read` for each candidate file. If a business entry's `related:` lists architecture entries (or vice versa), pull those too — they belong together.

4. **Conflict-detection pass** — run when `--against` is set OR when the user message that triggered this recall describes a proposed change.
   - For each relevant entry, scan its `Invariants` section (business) and its `When NOT to use` section (architecture).
   - If the proposed change violates an invariant or trips a "when not to use" clause, mark it a conflict.
   - Include the conflicting file path and **quote the violated line verbatim** alongside the proposed change's wording, so the user can adjudicate.

5. **Return a structured summary to the conversation.** Format:

```
## Recall: <query>

### Relevant business
- [Title](business/<slug>.md) — one-line summary of what it says.

### Relevant architecture
- [Pattern](architecture/<slug>.md) — what it provides; when used.

### Conflicts ⚠
- `business/<slug>.md` invariant "<verbatim quote>" is contradicted by the proposed change "<proposed wording>". Resolve before planning.
```

If no matches: *"No relevant entries. Knowledge base has N business, M architecture entries; none score above the relevance threshold."* Drop a section if it's empty.

## Relevance heuristics

- Exact slug match is the strongest signal.
- Hook / description word overlap is the next signal.
- Title-word overlap matters less.
- Boost entries whose `related:` list includes another entry you already matched — linked notes travel together.

You don't need a numeric score — a qualitative "definitely relevant / maybe / skip" is enough. Err toward including borderline matches; an extra read is cheap, a missed conflict is expensive.

## What NOT to do

- **Quote, don't paraphrase.** The user needs the original wording to judge a conflict.
- **Don't read every entry on every call** — that's what the INDEX is for. Scope ruthlessly to the top matches.
- **Inform, don't recommend.** This skill surfaces what is known; `plan-feature` decides the approach. Don't fold a recommendation into the summary.
