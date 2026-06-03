# Data Model

This note is the reusable reference for the orchestration layer's task, review, and plan-tracking data model. It is intended to be linked from task specifications as `[[data-model]]` and read alongside [[vault/README]].

## Overview

The current implementation models the workflow around three durable concepts:

- tasks that define units of work and allowed file scope
- feedback that records frontier review outcomes per iteration
- plan status that tracks machine-readable task state in `status.json`

This note documents both the implemented baseline and the future-state shape described in the PRD. When a section includes planned concepts that are not yet formalized in code, it is labeled explicitly.

## Implemented Entities

### Task

Implemented today in `orchestration/models.py`.

| Field | Type | Meaning |
|---|---|---|
| `id` | `str` | Zero-padded task identifier used in filenames and plan ordering. |
| `title` | `str` | Human-readable summary of the unit of work. |
| `status` | `TaskStatus` | Current workflow state for the task. Defaults to `pending`. |
| `agent` | `str` | Agent role name from `config.yaml`. Defaults to `dev`. |
| `depends_on` | `list[str]` | Task IDs that must be completed before this task starts. |
| `files_touched` | `list[str]` | Existing files the task is expected to modify. |
| `new_files_allowed` | `list[str]` | Directories where new files may be created. |

### TaskStatus

Implemented today in `orchestration/models.py`.

| Value | Meaning |
|---|---|
| `pending` | Ready to run once dependencies and file-scope constraints allow it. |
| `in_progress` | Currently assigned to an execution attempt. |
| `review` | Agent work is complete and waiting for frontier review. |
| `done` | Review passed and the task can be considered complete. |
| `blocked` | Execution cannot proceed without manual intervention. |

### Feedback

Implemented today in `orchestration/models.py`.

| Field | Type | Meaning |
|---|---|---|
| `task_id` | `str` | Task identifier the feedback applies to. |
| `verdict` | `Verdict` | Review outcome for the current iteration. |
| `iteration` | `int` | Revision-loop counter. Defaults to `1`. |

### Verdict

Implemented today in `orchestration/models.py`.

| Value | Meaning |
|---|---|
| `pass` | Task is approved for merge and completion. |
| `revise` | Task returns to the queue with review feedback attached. |
| `fail` | Task is blocked and requires manual intervention or replanning. |

### PlanStatus

Implemented today in `orchestration/models.py`.

| Field | Type | Meaning |
|---|---|---|
| `plan_id` | `str` | Stable identifier for the current plan. |
| `tasks` | `dict[str, TaskStatus]` | Machine-readable status snapshot for tasks in the plan. |

### Task Artifacts

Implemented today as sibling files next to the primary task markdown file under each plan's `tasks/` directory.

| Suffix | Producer | Meaning |
|---|---|---|
| `.resolved.md` | Orchestrator | The resolved task body plus inlined first-order vault context. |
| `.output.md` | Orchestrator | The local agent's final response text. |
| `.trace.md` | Orchestrator | Run trace content, including streamed response chunks, optional reasoning chunks, or blocking-mode heartbeat lines. |
| `.failure.md` | Orchestrator | Durable failure details for an execution attempt that did not reach `review`, including stage, error message, and recovery hint. |
| `.feedback.md` | Frontier review workflow | Planned feedback boundary for review results and revision context. The current execution loop recognizes this as an artifact suffix but does not yet consume feedback files. |

Primary task discovery must ignore these sibling artifacts so generated outputs are not mistaken for executable task files.

## Planned Entities

Planned in the PRD, not yet formalized in code.

- Richer feedback content that captures the markdown body of `feedback.md`, especially `Issues` and `Required Changes`
- Context assembly structures for resolved wiki-link blocks and token-budget prioritization
- Review packaging structures that bundle the original task spec, git diff, and feedback context for frontier review
- Stronger typing for agent roles so task frontmatter and `config.yaml` stay aligned

These concepts should remain consistent with the implemented entities above if they are later promoted into models.

## Relationships And Lifecycle

The orchestrator workflow described in the PRD creates the following lifecycle:

1. A task is planned with frontmatter and starts in `pending`.
2. Dependency checks and file-scope checks determine whether it can move to `in_progress`.
3. Agent execution produces changes within `files_touched` or `new_files_allowed`.
4. A successful execution attempt moves the task to `review`.
5. Frontier review creates feedback with one of three outcomes:
   - `pass` moves the task to `done`
   - `revise` returns the task to `pending` and increments iteration
   - `fail` moves the task to `blocked`

If orchestration setup or agent execution fails before `review`, the
orchestrator writes a sibling `.failure.md` artifact and moves the task to
`blocked`. Hard process exits can still leave a task in `in_progress`; the
next CLI run reports that state for manual inspection instead of auto-resetting
it.

At plan scope, `PlanStatus.tasks` is the machine-readable aggregation of those task states.

## Task Frontmatter Mapping

The PRD's task-file frontmatter maps directly to the current `Task` model.

```yaml
---
id: "001"
title: "Set up PostgreSQL schema"
status: pending
agent: dev
depends_on: []
files_touched:
  - src/db/models.py
  - tests/db/test_models.py
new_files_allowed:
  - src/db/migrations/
---
```

Mapping rules:

- `id`, `title`, `status`, `agent`, `depends_on`, `files_touched`, and `new_files_allowed` are the durable task fields
- `agent` is currently stored as a string but must correspond to a configured role in `config.yaml`
- `files_touched` and `new_files_allowed` define the declared write scope for automated execution

## Review And Feedback Model

Implemented today: the code model stores `task_id`, `verdict`, and `iteration`.

Planned in the PRD: each feedback file also carries markdown body sections that explain what failed and what must change next.

```yaml
---
task_id: "001"
verdict: revise
iteration: 2
---

## Issues
- Foreign key constraints do not yet match the ERD.

## Required Changes
- Update the migration so task output matches [[data-model#relationships-and-lifecycle]].
```

This split matters because the structured fields drive orchestration decisions while the markdown body carries corrective context for the next attempt.

## File Scope Rules

Implemented intent today:

- `files_touched` lists the existing files a task may edit
- `new_files_allowed` lists directories where the task may add new files

Planned workflow behavior from the PRD:

- the orchestrator validates git changes before commit
- out-of-scope changes are flagged instead of being committed automatically
- overlapping `files_touched` values are used to prevent unsafe parallel execution

These rules make task boundaries explicit for both humans and agents.

## Agent Role Mapping

Current role configuration lives in `config.yaml`.

| Role | Model | Prompt |
|---|---|---|
| `dev` | `<set-your-dev-ollama-model>` | `orchestration/prompts/dev.md` |
| `ux` | `<set-your-ux-ollama-model>` | `orchestration/prompts/ux.md` |

The PRD also describes a `review` role conceptually, but it is not yet represented in `config.yaml` as a dispatchable agent entry.

## Examples

Example task references that should remain stable across plans:

- `[[data-model]]` for the full note
- `[[data-model#task-frontmatter-mapping]]` for task schema details
- `[[data-model#review-and-feedback-model]]` for revision-loop behavior
- `[[data-model#file-scope-rules]]` for scope enforcement expectations
- `[[data-model#task-artifacts]]` for generated task artifact meanings

## References

- Project requirements: `PRD.md`
- Implemented models: `orchestration/models.py`
- Current role configuration: `config.yaml`
- Vault authoring rules: [[vault/README]]
