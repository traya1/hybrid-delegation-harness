---
name: review-dogfood
description: Review dogfooded task output for a single plan, scope-locked to that plan's directory. Confirms the plan and target task from status.json before reviewing. Use when reviewing local-delegation-framework/plans/<plan-id>/ output — NOT the harness source.
---

# Review dogfooded output — scope locked to one plan

You are reviewing **dogfooded output**, not the harness source.

The plan id is passed as the skill argument (e.g. `/review-dogfood manual-smoke-001`).
- If an argument was provided, treat it as `<planId>`.
- If NO argument was provided, ask the user for the plan id and STOP. Do not read anything yet.

Operate **read-only** for this entire session: confirm before reading task files, and never edit,
move, or create files in the plan directory.

## Step 0 — Orient from status.json (do this FIRST, before any review)
1. Read `local-delegation-framework/plans/<planId>/status.json`.
2. Report back to the user:
   - the `plan_id` found in the file, and
   - every task whose state is `review`, listed with its task id.
3. CONFIRM before proceeding. Ask explicitly:
   > "Is `<plan_id>` the correct plan to review, and is task `<id>` the target?"
   - If the user responds negatively, STOP and ask for the correct plan-id and/or task id.
     Do NOT read any task spec or output yet.
   - If the user responds affirmatively, continue to the review steps below.
4. If more than one task is in `review`, ask which task id to review before
   reading any task files. Do not assume.
5. If `status.json` is missing or has no task in `review`, tell the user and stop.

## In scope (read only these, and only after Step 0 is confirmed)
- `local-delegation-framework/plans/<planId>/plan.md`
- `local-delegation-framework/plans/<planId>/tasks/**`
- `local-delegation-framework/plans/<planId>/ADR/**`
- `local-delegation-framework/plans/<planId>/general-docs/**`
- `local-delegation-framework/plans/<planId>/status.json`
- the plan's target project directory at the repo root (the sample app the plan's
  tasks write to), if the plan declares one
## Hard boundary — do NOT open or reason about
- `orchestration/**`
- `tests/**`
- `local-delegation-framework/vault/**`
- `PRD.md`
- any other `plans/<other-plan-id>/` directory

## How to review (only after the plan + task are confirmed)
1. Read the confirmed task spec plus its frontmatter (`status`, `files_touched`,
   `new_files_allowed`, acceptance criteria).
2. Evaluate the `.output.md` (and `.resolved.md` / `.trace.md` if relevant) ONLY
   against that task's own spec and the plan-local `ADR/` and `general-docs/`.
3. Treat this plan directory as an opaque downstream project. The harness that
   produced the output is irrelevant to whether the output meets the spec.
4. Give a verdict (pass / revise) with reasons tied to the spec, not to harness
   internals. Do not "fix" output by referencing how the orchestrator works.

If a request would require reading harness source, STOP and tell the user you'd be
crossing the scope boundary, and ask them to switch modes instead.
