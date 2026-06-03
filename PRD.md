# AI Orchestration Layer — 80% Spec

## Overview

A file-based orchestration system that coordinates frontier AI models (GitHub Copilot / Claude Code) for planning and review with local Ollama agents for implementation. Markdown files in an Obsidian vault serve as the integration layer, leveraging Obsidian's wiki-linking and graph view as an enhanced RAG mechanism.

### Design Principles

- **Filesystem as integration layer** — No API glue between frontier and local models. Markdown files are the contract.
- **Obsidian-native** — Task files are first-class Obsidian notes with wiki-links, usable by both humans and agents.
- **Trunk-based development** — One short-lived branch per task, merge to `main` after frontier review passes.
- **Human-in-the-loop** — Planning, review triggers, and merges are manual. Execution is automated.

### Tech Stack

| Component | Technology |
|---|---|
| Orchestration framework | Microsoft Agent Framework |
| Language | Python 3.13 |
| Local LLM runtime | Ollama |
| Default local model | Team-selected Ollama model (configurable per agent role) |
| Frontier models | GitHub Copilot / Claude Code (in VS Code) |
| Knowledge base | Obsidian vault |
| Version control | Git, trunk-based with short-lived feature branches |

---

## Three-Phase Workflow

### Phase 1: Plan (Manual — Frontier Model)

The developer works in VS Code with a frontier model (Copilot / Claude Code) to produce:

1. `plan.md` — High-level architecture and decomposition rationale
2. Individual `task/*.md` files — One per actionable unit of work
3. Wiki-links to existing vault notes (ADRs, coding standards, data models, API contracts)

Inputs available to the frontier model during planning:

- Obsidian vault content via file linking
- Microsoft Learn MCP and/or web search for reference material
- Existing codebase context
- Plan Mode for structured reasoning

### Phase 2: Execute (Automated — Ollama Agents)

The developer triggers the orchestrator via CLI. The orchestrator:

1. Reads task status, selects the next eligible task
2. Resolves wiki-links into inline content (token-budgeted)
3. Creates a Git branch
4. Dispatches to the appropriate specialized agent
5. Validates file scope of changes
6. Commits and marks the task as `review`

### Phase 3: Review (Manual — Frontier Model)

The developer triggers review in the IDE. The frontier model:

1. Reads the Git diff and original task spec
2. Evaluates against acceptance criteria
3. Writes a `feedback.md` file with verdict
4. If `pass` → developer merges the branch
5. If `revise` → task returns to `pending` with feedback attached for the next agent run

---

## Directory Structure

```
local-delegation-framework/
├── plans/
│   └── {plan-id}/
│       ├── plan.md                  # High-level architecture from frontier
│       ├── tasks/
│       │   ├── 001-setup-db.md
│       │   ├── 001-setup-db.feedback.md
│       │   ├── 002-api-routes.md
│       │   ├── 002-api-routes.feedback.md
│       │   └── ...
│       └── status.json              # Machine-readable state tracker
└── vault/                           # Reusable reference notes

orchestration/
├── __main__.py                      # CLI entry point
├── orchestrator.py                  # Task dispatch and execution loop
├── context_resolver.py              # Wiki-link resolution + token budgeting
├── task_io.py                       # Task/status file I/O
├── models.py                        # Pydantic task/feedback/status models
├── config.py                        # Config loading and path resolution
├── agents/
│   ├── dev_agent.py                 # Software development agent
│   ├── ux_agent.py                  # UX/UI agent
│   └── review_agent.py              # Packages diffs for frontier review
└── prompts/
  ├── dev.md
  └── ux.md
```

---

## Task File Schema

Task files live in the Obsidian vault and serve two consumers: the developer (via Obsidian UI) and the Ollama agent (via the orchestrator's link resolver).

```markdown
---
id: "001"
title: "Set up PostgreSQL schema"
status: pending | in_progress | review | done | blocked
agent: dev
depends_on: []
files_touched:
  - src/db/models.py
  - tests/db/test_models.py
new_files_allowed:
  - src/db/migrations/
---

## Context
(Why this task exists, how it fits into the plan)

## Specification
See [[ADR-003-database-design]] for the chosen approach.
Follow patterns in [[coding-standards#database]].

## Reference
- API contract: [[api-contract#endpoints]]
- Data model: [[data-model]]

## Constraints
- Stack: PostgreSQL 18, asyncpg, Alembic
- Must pass: `pytest tests/db/`

## Acceptance Criteria
- [ ] Migrations run cleanly on empty database
- [ ] All tables from [[data-model]] are present
- [ ] Foreign key constraints match the ERD
```

### Frontmatter Fields

| Field | Type | Description |
|---|---|---|
| `id` | string | Zero-padded task identifier |
| `title` | string | Human-readable summary |
| `status` | enum | `pending`, `in_progress`, `review`, `done`, `blocked` |
| `agent` | string | Agent role to dispatch to (maps to `config.yaml`) |
| `depends_on` | list[string] | Task IDs that must be `done` before this task starts |
| `files_touched` | list[string] | Existing files this task is expected to modify |
| `new_files_allowed` | list[string] | Directories where new files may be created |

---

## Feedback File Schema

One feedback file per task, written by the frontier model during the review phase.

```markdown
---
task_id: "001"
verdict: pass | revise | fail
iteration: 1
---

## Issues
(What doesn't meet the spec or acceptance criteria)

## Required Changes
(Specific instructions for the agent on what to fix)
```

### Verdict Definitions

| Verdict | Effect |
|---|---|
| `pass` | Task status → `done`. Developer merges the branch. |
| `revise` | Task status → `pending`. Orchestrator feeds task + feedback to agent on next run. Iteration counter increments. |
| `fail` | Task status → `blocked`. Requires manual intervention or re-planning by the frontier model. |

---

## Obsidian Wiki-Link Resolution

Task files use `[[wiki-links]]` for human readability in Obsidian. The orchestrator resolves these into inline content before passing the assembled prompt to the Ollama agent.

### Resolution Logic

```python
def resolve_task_context(task_path: Path, vault_path: Path, token_budget: int) -> str:
    """
    1. Parse frontmatter separately
    2. Find all [[link]] and [[link#heading]] references in the body
    3. Read referenced files from the vault
    4. Extract relevant sections (if #heading is specified)
    5. Assemble into numbered context blocks
    6. Truncate/prioritize within token budget
    7. Return fully resolved, self-contained prompt
    """
```

### Token Budget Prioritization

When the total resolved content exceeds the agent's token budget, prioritize in this order:

1. **Specification section** — the core of what to build
2. **Constraints** — non-negotiable requirements
3. **Acceptance criteria** — definition of done
4. **Feedback from prior iteration** (if `revise` loop)
5. **Referenced documents** — truncated or summarized as needed
6. **Context section** — background, can be dropped first

Starting budget: **4,000 tokens** of usable context for agent input. Adjust empirically based on output quality per model.

---

## Agent Configuration

### config.yaml

```yaml
orchestration:
  vault_path: local-delegation-framework/vault
  plans_dir: local-delegation-framework/plans
  max_retries: 3
  default_token_budget: 75000

agents:
  dev:
    model: <set-your-dev-ollama-model>
    temperature: 0.3
    system_prompt_path: orchestration/prompts/dev.md
  ux:
    model: <set-your-ux-ollama-model>
    temperature: 0.5
    system_prompt_path: orchestration/prompts/ux.md

git:
  auto_branch: true
  branch_prefix: "task/"
  commit_prefix: "feat"
```

### Agent Roles

| Agent | Responsibility |
|---|---|
| `dev` | Backend/frontend code, database migrations, tests |
| `ux` | UI components, styling, layout, accessibility |
| `review` | Packages git diffs and task context into structured summaries for frontier review |

Additional agent roles can be added by creating a new agent class extending the Agent Framework's `Agent` base class and registering it in `config.yaml`.

---

## Git Strategy: Trunk-Based with Short-Lived Branches

### Branch Lifecycle

```
main ──────────────────────────────────────────────────────►
  ├─ task/001-setup-db ──────── merge ─┤
  ├──── task/002-api-routes ──────── merge ─┤
  ├─ task/003-auth (depends on 002) ────────── merge ─┤
```

### Rules

1. Each task gets its own branch: `task/{id}-{slug}`
2. Branch is created from latest `main`
3. Agent commits to the branch
4. Developer merges to `main` after `verdict: pass` (via PR or direct merge)
5. Merge conflicts are not auto-resolved — they signal a missed dependency in the planning phase

### Parallel Execution Guard

The orchestrator prevents parallel execution of tasks with overlapping `files_touched`:

```python
def can_start(task: Task, in_progress: list[Task]) -> bool:
    active_files = set()
    for t in in_progress:
        active_files.update(t.files_touched)
    return not active_files.intersection(task.files_touched)
```

Tasks with disjoint file scopes may run in parallel. Tasks with overlapping scopes are sequenced automatically.

---

## Orchestrator Lifecycle

```mermaid
flowchart TD
    S1["1. Developer writes plan + tasks<br/>(frontier model, IDE)"]
    S2["2. Developer triggers orchestrator (CLI)"]
    S3["3. Read status.json → pick next pending task<br/>(dependencies satisfied, no file-scope conflict)"]
    S4["4. Resolve [[wiki-links]] → assemble prompt<br/>(token-budgeted, prioritized)"]
    S5["5. Create git branch: task/{id}-{slug}"]
    S6["6. Dispatch to Agent Framework agent (by role)<br/>Agent writes code to working tree"]
    S7["7. Validate changes against files_touched scope<br/>Flag violations, do not commit out-of-scope changes"]
    S8["8. Commit → task status = review"]
    S9{"9. Developer triggers review (frontier model, IDE)<br/>Frontier reads diff + task spec → writes feedback"}
    PASS["Developer merges<br/>Status → done"]
    REVISE["Status → pending"]

    S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7 --> S8 --> S9
    S9 -->|verdict: pass| PASS
    S9 -->|verdict: revise| REVISE
    REVISE -->|loop to step 3| S3
```

---

## Scope Validation

The orchestrator enforces that agent changes stay within the declared file scope of the task.

```python
def validate_changes(task: Task) -> list[str]:
    changed = get_git_diff_files()
    allowed = set(task.files_touched)
    # Allow new files only under declared directories
    for f in changed:
        if f not in allowed:
            if not any(f.startswith(d) for d in task.new_files_allowed):
                violations.append(f)
    return violations
```

If violations are found, the orchestrator flags them and does not commit. The developer decides whether to expand the task scope or treat it as an agent error.

---

## Build Sequence

### Increment 1: Foundation

- Define task and feedback markdown schemas (frontmatter + body)
- Implement `status.json` reader/writer
- Build the orchestrator skeleton: read tasks, enforce dependency order, dispatch to a single dev agent
- Basic wiki-link resolver (literal file inclusion, no token budgeting yet)
- Git branch creation and scoped commit logic

### Increment 2: Feedback Loop

- Implement `review_agent.py` — packages diffs into structured summary
- Wire the feedback.md write path for frontier review in IDE
- Orchestrator handles `revise` → re-queue with feedback context
- Add iteration counter and max retry logic

### Increment 3: Multi-Agent + Tuning

- Add UX agent and any additional specialized agents
- Implement token budgeting in the wiki-link resolver
- Tune prompt assembly per agent role and model
- Add parallel task execution for disjoint file scopes

---

## Known Unknowns (The Other 20%)

These will be resolved through building and iterating:

| Area | Question | Resolution approach |
|---|---|---|
| Token budget | What's the optimal context size per agent role and model? | Start at 4K, measure output quality, adjust |
| Task granularity | How prescriptive should frontier task specs be? | Track retry rates — high retries = too vague, zero retries = possibly over-specified |
| Context agent | Is a dedicated agent for gathering codebase context worthwhile? | Build without it first, add if prompt assembly becomes a bottleneck |
| Feedback format | What feedback structure actually corrects agent behavior vs. causing repeated mistakes? | Log feedback→outcome pairs, look for patterns |
| Model selection | Which Ollama models perform best per agent role? | Swap models in config.yaml, compare output quality on same tasks |
| Obsidian plugin | Would an Obsidian plugin for status visualization or task creation add value? | Defer until the core loop is stable |
