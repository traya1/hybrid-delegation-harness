# Plans Directory

This directory is intentionally empty in the staged export. It exists to document the plan shape that downstream users create for their own work.

Each plan lives under its own directory:

```text
local-delegation-framework/plans/<plan-id>/
  plan.md
  status.json
  tasks/
    001-some-task.md
```

## Required Files

- `plan.md` stores the human-readable plan narrative.
- `status.json` stores machine-readable task state.
- `tasks/*.md` stores executable task specifications with YAML frontmatter.

## status.json Shape

```json
{
  "plan_id": "<plan-id>",
  "tasks": {
    "001": "pending"
  }
}
```

## Task Frontmatter Shape

```yaml
---
id: "001"
title: "Describe the task"
status: pending
agent: dev
depends_on: []
files_touched: []
new_files_allowed: []
---
```

## Generated Sibling Artifacts

The orchestrator may create sibling files next to the primary task file:

- `.resolved.md`
- `.output.md`
- `.trace.md`
- `.failure.md`
- `.feedback.md`

These are execution or review artifacts. They belong to the downstream plan, not to the reusable harness source.

## Notes

- Keep task IDs aligned between task frontmatter and `status.json`.
- The orchestrator ignores generated sibling artifacts when it discovers primary task files.
- Reusable reference material belongs in `[[vault/data-model]]`, `[[vault/api-contract]]`, and the rest of `local-delegation-framework/vault/`.
- For the operator workflow, see [docs/OPERATIONS.md](../../docs/OPERATIONS.md).
