---
name: handover-frontend
description: Produce a self-contained backend→frontend handover doc in docs/handovers/ describing new/changed endpoints (method, path, auth, request, response, errors), invariants the UI must respect, and frontend asks — in frontend-facing language. Use when backend work with a UI surface ships, after /plan-feature, or when the user asks to hand off to frontend.
---

# Frontend Handover Skill

Write a self-contained document that lets the frontend team implement against new
backend work **without** reading the backend session, the backend code, or the
planning history. The doc is the contract.

## When to invoke

- A backend feature is shipped (or merged into a feature branch) and needs UI work.
- The user says "write a handover for the FE team", "doc this for frontend",
  `/handover-frontend`, or similar.
- During `plan-feature`'s post-approval reminders you flagged that a handover would
  be needed.

Do NOT invoke:

- Mid-implementation when the backend isn't settled yet (the doc would go stale).
- For BE-only changes with no UI surface.

## Inputs

- `--from-plan <slug>` — base on `.claude/plans/<slug>.md`. **Preferred** — pairs
  directly with `plan-feature`; the plan already carries the business idea,
  invariants, and Given/When/Then scenarios.
- `--from-business <slug>` — base on `.claude/knowledge/business/<slug>.md` when
  the feature shipped without a plan (or the plan is stale) but `learn` filed it.
- No flag — ask the user which source artifact to base the handover on (a plan, a
  branch, or a verbal description).

## Output location

`docs/handovers/<YYYY-MM-DD>-<slug>.md` — **visible**, not under `.claude/`. The FE
team consumes this; it lives in the doc tree. Create `docs/handovers/` if missing.

## Required structure

```markdown
# Handover: <Feature> — backend → frontend

**Date:** <YYYY-MM-DD>
**Source plan:** `.claude/plans/<slug>.md` (or "verbal, this session")
**Backend status:** <Merged into main / On branch X / Ready for QA>

## 1. Business idea
<Short prose, from the plan's "Business idea" section, lightly edited for an FE
audience. No backend jargon.>

## 2. Why / what for
<Motivation. Why this matters to the user. What problem it solves.>

## 3. Invariants the UI must respect
<Bullet list. Rules the UI has to mirror: disable a button, hide a field, block a
re-submit, respect a deadline/limit. Each one is something the UI can get wrong.>

## 4. Flow
<Step by step. Who triggers it, what happens server-side, what the UI sees back.
Text-form sequence diagrams welcome.>

## 5. Backend changes

### Endpoints
For each new/changed endpoint:

- **`METHOD /path`** — short description.
  - **Auth:** <none | bearer | cookie>
  - **Request:**
    ```json
    { "<field>": "<type — constraint>" }
    ```
  - **Response (success):** status code + body schema.
  - **Errors:** each error case with status code + body shape.

### New error codes
<Any new error responses the FE must handle, with the status code the UI will
actually receive.>

### New public config
<Public-facing config the FE needs (new public keys, new origins, new feature
flags). Skip if none.>

### Breaking-change notes
<If this breaks an existing contract, what FE must update. Skip if not.>

## 6. Frontend asks
What the FE team needs to build. Be concrete.

- **UI surface:** screens/components affected.
- **Validation:** what to validate client-side (mirror the server invariants).
- **Error handling:** which error codes map to which user-facing messages.
- **Empty / loading / error states.**
- **Accessibility / i18n notes** (if any).

## 7. Test scenarios for FE (Given/When/Then)
<Carry the scenarios from the plan into FE-flavored form. Map server outcomes to
user-visible UI outcomes.>

- **Scenario:** <name>
  - Given <UI state>
  - When <user action>
  - Then <UI outcome> (and: backend received `<request>` → returned `<response>`).

## 8. Open questions for FE
<Anything you couldn't answer from the backend side. Skip if none.>
```

## Process

1. **Locate the source artifact.** With `--from-plan <slug>`, read
   `.claude/plans/<slug>.md`; with `--from-business <slug>`, read
   `.claude/knowledge/business/<slug>.md` and its linked architecture entry. With no flag, ask the user what to base it on.
2. **Pull sections 1–4 + 7** from the source's `Why`, `Business idea`,
   `Invariants`, `Business scenarios`, and flow.
3. **For section 5 (backend changes), read the actual implementation** — don't
   paraphrase from the plan:
   - For each new endpoint, read its route and schema files
     (`src/<module>/presentation/endpoints.py` and `schemas.py`) and cite
     the real request/response shapes, including whether a field is a UUID,
     enum, or nullable.
   - **Confirm every error status code against the maps** — shared codes in
     `src/shared/presentation/http/exceptions.py`, module codes in
     `src/<module>/presentation/errors.py` — they are the source of truth for what
     HTTP status a given error code resolves to. Don't guess 400 vs 409 vs 422.
4. **Translate scenarios from BE language to FE language** in section 7. Each
   Given/When/Then must make sense to a developer who hasn't seen the backend.
5. **Write the file** to `docs/handovers/<YYYY-MM-DD>-<slug>.md`.
6. **Report:** path written + a one-line summary suitable for posting in chat to the
   FE team.

## Idempotency

- If a handover for the same `<slug>` exists for an **earlier** date, leave it. The
  new handover gets today's date prefix and supersedes it — reference the prior doc
  at the top (*"Supersedes `docs/handovers/<prior-date>-<slug>.md`"*).
- If a handover for **today's** date and the same slug already exists, edit it in
  place — don't create a duplicate.

## Style

- Write for an FE developer who hasn't read the backend code. **No backend jargon** —
  never "handler", "Protocol", "command", "query"; say "endpoint", "request",
  "response".
- Be concrete with shapes. If a response has a UUID, say so (and what it
  represents).
- Keep prose tight. The doc gets skimmed first; nobody reads 500 words to find the
  request schema.
