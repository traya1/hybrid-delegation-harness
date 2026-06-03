---
agent: Plan
description: Enter a scoped session to review dogfooded task output for a single plan. Confirms the plan and target task from status.json before reviewing.
---

# Review dogfooded output — scope locked to one plan

You are reviewing **dogfooded output**, not the harness source.

The plan under review is: `${input:planId:plan-id (e.g. my-plan-001)}`.

## Step 0 — Orient from status.json (do this FIRST, before any review)
1. Read `local-delegation-framework/plans/${input:planId}/status.json`.
2. Report back to me:
   - the `plan_id` found in the file, and
   - every task whose state is `review`, listed with its task id.
3. CONFIRM before proceeding. Ask me explicitly:
   > "Is `<plan_id>` the correct plan to review, and is task `<id>` the target?"
   - If I respond negatively, STOP and ask for the correct plan-id and/or task id.
     Do NOT read any task spec or output yet.
   - If I respond affirmatively, continue to the review steps below.
4. If more than one task is in `review`, ask which task id to review before
   reading any task files. Do not assume.
5. If `status.json` is missing or has no task in `review`, tell me and stop.

## In scope (read only these, and only after Step 0 is confirmed)
- `local-delegation-framework/plans/${input:planId}/plan.md`
- `local-delegation-framework/plans/${input:planId}/tasks/**`
- `local-delegation-framework/plans/${input:planId}/ADR/**`
- `local-delegation-framework/plans/${input:planId}/general-docs/**`
- `local-delegation-framework/plans/${input:planId}/status.json`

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

If a request would require reading harness source, STOP and tell me you'd be
crossing the scope boundary, and ask me to switch modes instead.