---
name: create-new-task
description: Convert a finalized plan (from Plan mode / the current conversation) into a new NNN-<task-title>.md task file in a dogfood plan's tasks/ directory, with WS0 validation evidence (validated_refs frontmatter + sibling .validation.md), and register it in status.json as pending. The one workflow allowed to write into local-delegation-framework/plans/. Use when authoring a new dogfood task — NOT when reviewing output or developing harness source.
---

# Create a new dogfood task from a finalized plan

You are the **planning tier** authoring a new task file. This is the one
workflow that is ALLOWED to write into `local-delegation-framework/plans/`.
You are NOT reviewing output and NOT developing harness source.

The plan id is passed as the skill argument (e.g. `/create-new-task my-plan-001`).
- If an argument was provided, treat it as `<planId>`.
- If NO argument was provided, ask the user for the plan id and STOP. Do not read anything yet.

## Source of the task content
Use the plan/feature description from the current conversation (typically produced in
Plan mode) as the basis for the new task. If no plan content is present in the
conversation, STOP and ask the user to provide or point to it.

## Step 1 — Determine the task number (do this FIRST)
1. Read `local-delegation-framework/plans/<planId>/status.json`.
2. List `local-delegation-framework/plans/<planId>/tasks/`.
3. Find the highest existing `NNN-` filename prefix among `*.md` task specs
   (ignore `.output.md` / `.resolved.md` / `.trace.md` / `.failure.md` /
   `.validation.md` / `.feedback.md` / `.eval.md` siblings).
4. Compare the task file prefixes with the task IDs already present in
   `status.json`.
5. The new number is highest + 1 across both sources, zero-padded to three
   digits (e.g. `002`). If neither source has numbered tasks, start at `001`.

## Step 2 — Derive the filename and title
1. Title: a concise human-readable task title from the plan content.
2. Slug: lowercase the title, replace spaces/punctuation with hyphens.
3. Filename: `<NNN>-<slug>.md` placed in
   `local-delegation-framework/plans/<planId>/tasks/`.

## Step 3 — Build the frontmatter (mirror existing tasks exactly)
Emit YAML frontmatter with these keys, in this shape:
```yaml
---
agent: dev            # default to dev; ask only when the work is clearly/ambiguously UX
depends_on: []        # list prior task ids this blocks on, e.g. ['001']
files_touched: []     # leave [] unless the plan names specific files
id: '<NNN>'           # quoted string, same number as the filename prefix
new_files_allowed: [] # leave [] unless the plan permits new files/dirs
status: pending       # ALWAYS pending for a newly authored task
title: <Title from Step 2>
validated_refs: []    # REQUIRED non-empty — see Step 4
---
```

## Step 4 — Validate the work and record evidence (REQUIRED since WS0)
The orchestrator REFUSES dispatch when validation evidence is missing. Follow the
**validation** skill (`.agents/skills/validation/SKILL.md`):
1. Validate the planned approach against the authoritative source for its topic
   (Microsoft Learn MCP / Context7 / repo skills / vault notes).
2. Fill `validated_refs` with one citation line per source:
   `<source-id>: <locator> — <what was verified> (accessed YYYY-MM-DD)`.
3. Author the sibling evidence artifact `tasks/<NNN>-<slug>.validation.md`
   (sources consulted, what each confirmed, conclusions).

## Step 5 — Build the task body
Convert the plan content into these sections:
- `## Context` — why the task exists and how it fits the plan.
- `## Specification` — the concrete, actionable requirements.
- `## Reference` — `[[wiki-links]]` to plan-local `ADR/` and `general-docs/`
  notes (and vault notes via `[[vault/<name>]]` only when intended).
Preserve any wiki-links already present in the plan content. Do not invent
links to notes that do not exist under this plan or the vault.

## Step 6 — Confirm before writing
Show the user the proposed:
- full file path,
- complete frontmatter, and
- the exact `status.json` addition (`"<NNN>": "pending"`), and
- section headings (with a short summary of each), and
- the `.validation.md` evidence summary.
Ask: "Create this task file?" Only write after the user confirms.

## Step 7 — Write the task, evidence, and status entry
After confirmation:
1. Create the single new task file from Step 2.
2. Create the sibling `tasks/<NNN>-<slug>.validation.md` evidence artifact.
3. Add the new task ID to `local-delegation-framework/plans/<planId>/status.json`
   with status `pending`, preserving existing task entries.
4. Do not change the state of any existing task.

## Hard boundaries
- Write ONLY the single new `tasks/<NNN>-<slug>.md` file, its
  `.validation.md` sibling, and the matching `status.json` entry for `<NNN>`.
- Keep the new task frontmatter status and `status.json` value aligned as
  `pending`; the orchestrator selects pending tasks from `status.json`.
- Do NOT edit other task files, harness source (`orchestration/**`, `tests/**`),
  or `local-delegation-framework/vault/**`.
- Do NOT advance or set any status other than `pending`.
