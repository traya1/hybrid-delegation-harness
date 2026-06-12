# Knowledge Base

This directory is the reusable knowledge base for the local delegation harness. It is intended to hold durable project context that both humans and agents can reference from Obsidian notes and task files.

## Why This Harness Exists

The local delegation harness is a hybrid, file-based workflow for moving work across the
software lifecycle: a high-capability frontier model **plans and architects** the work, and a
**local model handles the high-volume implementation**. Markdown files in this Obsidian vault are
the integration layer between the two tiers — there is no API glue. The sections below describe
the intent behind the design. Each pillar is labeled with what is **built today** versus what is
**direction**, so the story stays honest about the current state of the code.

> The two tiers are kept deliberately separate. The frontier phase is **manual** — a human drives
> a frontier model inside VS Code. The local execution phase is **automated** by the orchestrator.
> The handoff between them is a markdown contract, not an end-to-end automated pipeline.

```mermaid
flowchart TB
    subgraph plan["Phase 1 — Plan &amp; Architect (manual, frontier)"]
        direction TB
        F["Developer + most performant<br/>frontier model of choice<br/>(strong reasoning + multimodal)"]
        P["plan.md + tasks/*.md with wiki-links<br/>+ validated_refs + .validation.md evidence"]
        F --> P
    end

    subgraph execute["Phase 2 — Execute (automated, local)"]
        direction TB
        O["harness run<br/>(MAF functional workflow)"]
        G["Validation gate:<br/>evidence present or refuse dispatch"]
        R["Resolve wiki-links<br/>+ token budget"]
        L["Local model via Ollama<br/>(toolset-equipped agent)"]
        A["Hard-copy artifacts:<br/>.resolved.md / .output.md<br/>.trace.md / .failure.md"]
        O --> G --> R --> L --> A
    end

    subgraph review["Phase 3 — Review (manual, frontier)"]
        direction TB
        V["Review gate pause<br/>(disposable checkpoint in .checkpoints/)"]
        D{"harness run --verdict"}
        E["harness eval (optional)<br/>.eval.md / .eval.json"]
        V --> D
    end

    P -->|status.json| O
    A -->|status: review| V
    D -->|pass| DONE["status: done"]
    D -->|revise + .feedback.md| O
    D -->|fail| BLOCKED["status: blocked"]
    D -.-> E

    L -.->|OTLP traces today| OBS["Aspire dashboard<br/>(Log Analytics: direction)"]
    A -.->|frontmatter as records| DB["Portable storage / data platform<br/>(minimal ETL/ELT)"]
```

### Pillar 1 — Hybrid Cloud/Local Economics (design philosophy)

The harness assumes the developer reaches for the **most performant frontier model of their
choice** when planning and architecting, because that phase benefits most from strong reasoning
and multimodal capability. Implementation work — which is higher volume and more repetitive — is
delegated to a local model served by Ollama, where each token is effectively free once the
hardware exists.

The motivating rationale is cost: as AI providers move toward usage-based billing, spending
frontier-model tokens on every line of implementation scales poorly. Concentrating the expensive
reasoning where it adds the most value, and pushing volume implementation onto local hardware,
keeps the loop economical. This is the **philosophy behind the split**, not a metering or
cost-tracking feature in the code.

### Pillar 2 — Bridging the Technical and Functional Lifecycle (direction)

The longer-term aim is to bridge the **technical** and **functional** sides of application
lifecycle management: connecting the architecture and implementation loop to the planning and
review activities that surround it. Today the harness implements the technical inner loop —
**plan → execute → review** — with planning and review driven manually by a frontier model and
implementation automated locally. Broader functional-lifecycle integration (requirements,
change, and release workflows) is direction, not a current capability.

### Pillar 3 — Hard-Copy Traceability (built today, with a scaling path)

Every local execution writes durable, human-readable artifacts next to the task file:

- `{task-stem}.resolved.md` — the fully assembled prompt, with wiki-links inlined
- `{task-stem}.output.md` — the local model's final response
- `{task-stem}.trace.md` — run trace: streamed chunks, optional reasoning, heartbeat lines
- `{task-stem}.failure.md` — failing stage, exception details, and a recovery hint

These on-disk "hard copies" make each run inspectable and reviewable without any
external service, and review and evaluation add more of them: `.feedback.md` records
each verdict and `.eval.md` / `.eval.json` record per-task scoring. The first leg of
the scaling path is already built: orchestrator and agent spans export over OTLP into
the **Aspire dashboard** when instrumentation is enabled. Longer-retention platforms —
for example Log Analytics — remain **direction**. See [[data-model#task-artifacts]] for
the artifact schema.

### Pillar 4 — Frontmatter as Portable Records (built today; database layer is direction)

Task and feedback files use YAML frontmatter to model record-like metadata — `id`, `title`,
`status`, `agent`, `depends_on`, `files_touched`, `new_files_allowed`, `validated_refs` for tasks, and `task_id`,
`verdict`, `iteration` for feedback. The orchestrator parses this frontmatter as the source of
record state and updates only the fields it owns (such as `status`), preserving the rest.

Because the frontmatter keys are the canonical field names, the documentation can move between
storage and data platforms with minimal ETL/ELT effort: a future database-backed layer is expected
to adapt to these field names, enum values, note names, and heading anchors rather than forcing a
rename pass across tasks and notes. As [[api-contract]] states, the contract is "file-based first,"
and stable identifiers "reduce transformation work later." The frontmatter-as-record model is built
today; the database/data-platform layer that consumes it is direction. See [[data-model]] for the
record schema.

## How the Vault Fits the Project

The project is organized around two different kinds of markdown content:

- `local-delegation-framework/vault/` stores reusable reference material
- `local-delegation-framework/plans/` stores execution-specific plans, tasks, feedback, and status files

In the workflow described by the project PRD, frontier models create plans and task files under `plans/`, and those task files link back to notes in this vault using Obsidian wiki-links. The orchestrator is intended to resolve those links into inline context before dispatching work to local agents.

See also [[plans/README]] for the on-disk plan layout that the current CLI expects.

## What Belongs Here

Use the vault for information that should remain useful across multiple plans or tasks:

- Architecture Decision Records (ADRs)
- Coding standards and implementation patterns
- Data models, schemas, and entity definitions
- API contracts and interface notes
- Shared reference material that tasks may link to repeatedly

Do not use the vault for task-local progress tracking, task status, or review feedback. Those belong under `plans/`.

### Vault vs Plan-Local Docs

Reference material has two homes, distinguished by scope:

- **`vault/`** — harness-wide knowledge that outlives any individual plan
  (ADRs about the orchestrator itself, the data model, the api contract,
  developer guidelines). These notes are stable across projects.
- **`plans/<plan-id>/general-docs/`** and **`plans/<plan-id>/ADR/`** —
  project-scoped reference material that exists only because of *that*
  plan (e.g. the GitLab API surface a CLI project wraps, an ADR about
  defaulting to Azure OpenAI for a specific app). These notes ride with
  the plan and are deleted when the plan is retired.

The context resolver searches a task's plan directory recursively first
(skipping `tasks/`), then falls back to the vault. This means bare
wiki-links like `[[agent-framework-providers]]` resolve to a plan-local
note when one exists and to a vault note otherwise. On collision the
plan-local copy wins and the collision is logged. Use the explicit
`[[vault/<name>]]` form when you want to force the vault lookup.

## Authoring Guidance

Write notes so they can be read directly by a contributor and also survive extraction into agent context.

- Prefer one topic per note
- Use clear headings so tasks can reference specific sections
- Keep assumptions explicit instead of relying on surrounding vault context
- Favor stable note names so wiki-links do not churn across plans
- Treat each note as reusable source material, not a scratchpad

Notes that tend to work well here include:

- `ADR-001-agent-selection`
- `coding-standards`
- `[[data-model]]`
- `[[api-contract]]`

Starter reference notes in this vault:

- [[data-model]] documents the orchestration layer's task, feedback, and plan-tracking schema
- [[api-contract]] defines the file-based contract surface between planning, execution, and review
- [[ADR-001-vault-context-assembly]] records why reusable context lives in the vault and how note structure should support future prompt assembly
- [[dev-worker-guidelines]] captures the prove, protect, stabilize, and harden workflow used by the developer prompt

## Wiki-Link Conventions

Task files are expected to reference vault content with standard Obsidian wiki-links:

- `[[data-model]]` for a full note
- `[[coding-standards#database]]` for a specific section
- `[[ADR-003-database-design]]` for a decision record

When authoring notes, assume links may eventually be resolved into plain inline markdown for an agent prompt. Heading structure and section clarity matter because section-level links are part of the intended prompt-assembly flow.

## Current Implementation Status

The repository now has a runnable end-to-end loop built on the Microsoft Agent
Framework (MAF) stack: a `harness` CLI, a functional-workflow run loop with a human
review gate, identity-scoped toolsets, validation-gated dispatch, per-task evals, and
OpenTelemetry export into the Aspire dashboard.

Present in the current repo state:

- A `harness` console script (installed by `pip install -e .`) with subcommands `run`,
  `status`, `devui`, `eval`, and `doctor`; the legacy
  `python -m orchestration --plan-id` form still works and routes to `run` (the Aspire
  AppHost uses it)
- A MAF functional-workflow run loop (see [[ADR-002-maf-workflow-functional-api]]) with
  stages: select task → validation gate → agent preflight → context resolution → agent
  dispatch → review gate; workflow checkpoints live under `<plan>/.checkpoints/` and
  are disposable recovery state — the files stay canonical
- A validate-before-execute dispatch gate: a task must carry a non-empty
  `validated_refs` frontmatter list and a non-empty sibling `NNN-<task>.validation.md`
  evidence artifact, or it is blocked with a `.failure.md` before any agent runs
- A review gate that pauses the workflow after dispatch; verdicts are applied with
  `harness run --plan-id <id> --task-id <NNN> --verdict pass|revise|fail`, writing a
  `.feedback.md` artifact (`pass` → `done`, `revise` → `pending`, `fail` → `blocked`)
- An identity→toolset registry in `config.yaml`: each agent role names a toolset
  (`dev` → `local-dev` with an auto-approve policy, `ux` → `local-readonly` with a deny
  policy); every toolset force-includes the Microsoft Learn and Context7 MCP servers so
  unattended agents can satisfy the validation policy; destructive shell patterns are
  refused under every policy and `git push` is never available
- Per-task evaluation via `harness eval`: deterministic checks (frontmatter schema,
  validation evidence shape, artifact presence, wiki-link resolution, `files_touched`
  scope) plus a binary LLM judge against the OpenAI-compatible endpoint configured
  under `eval.judge` in `config.yaml`; results land in `.eval.md` / `.eval.json`
  sibling artifacts
- OpenTelemetry wiring in `orchestration/observability.py`, enabled by
  `ENABLE_INSTRUMENTATION` or a configured `OTEL_EXPORTER_OTLP_ENDPOINT`; the Aspire
  AppHost exports orchestrator traces to its dashboard
- Aspire AppHost wiring that reads the agent models dynamically from `config.yaml` and
  auto-pulls every distinct model before starting the orchestrator, so the AppHost can
  never drift from the config
- Pydantic models for tasks (including `validated_refs`), feedback, and plan status;
  see [[data-model]]
- Wiki-link resolution for full-note and section-level (`#heading-slug`) references,
  with plan-local-then-vault precedence, section extraction, and budget-based
  truncation reporting; see [[api-contract#context-resolution-contract]]
- Artifact writing per run: `.resolved.md`, `.output.md`, `.trace.md` on success,
  `.failure.md` plus `blocked` status on failure; see [[data-model#task-artifacts]]
- Active plans under `plans/`: `manual-smoke-001` (an ongoing dogfood project) and
  `harness-improvements` (the harness's own improvement tasks)

Still scaffolded or stubbed:

- Orchestrator-side git automation (`orchestration/git_ops.py`): auto-branch, scope
  validation, and commit-on-success are still TODO — though dispatched agents do hold
  policy-guarded `git_status` / `git_diff` / `git_create_branch` / `git_commit` tools
- Feedback integration into re-dispatch: `.feedback.md` is written on every verdict but
  is not yet inlined into the next run's resolved context
- Retry policy beyond the review loop: `max_retries` exists in `config.yaml` but is not
  read; a `revise` verdict plus a fresh `harness run` is the retry mechanism
- Review-context packaging for frontier review (review is a human-in-the-loop gate, not
  an agent role)

Treat this vault as live reusable source material for the current prompt-assembly flow,
while keeping in mind that orchestrator-side git automation and review packaging are
still deferred.

## Agent Prompt Configuration Pattern

Agent system prompts are config-driven. The agent entries in `config.yaml` define the
runtime role configuration: the model, temperature, `system_prompt_path`, and
`toolset`. The prompt text itself lives in markdown files under
`orchestration/prompts/`. For the current role-to-model-to-prompt mapping, see
[[data-model#agent-role-mapping]].

The runtime flow is:

1. `orchestration.config.load_config()` reads `config.yaml` and resolves each agent's
   `system_prompt_path` relative to the config file directory.
1. The workflow's dispatch step calls
   `orchestration.agent_registry.build_agent(config, role)` — the single shared entry
   point used by the orchestrator and DevUI alike.
1. `build_agent()` retrieves the role's config with `get_agent_config()`, resolves the
   role's named toolset into a concrete tool list with
   `orchestration.toolsets.resolve_agent_tools()`, and dispatches to the matching
   factory.
1. The role factory, such as `orchestration/agents/dev_agent.py` or
   `orchestration/agents/ux_agent.py`, reads `system_prompt_path` from disk and passes
   the file contents as `instructions`, plus the resolved tools, to the Agent Framework
   client.

The factory is therefore not the source of truth for prompts or tools: prompt selection
is owned by `config.yaml`, prompt content is owned by the markdown file referenced by
`system_prompt_path`, and tool composition is owned by the toolset registry. Factories
stay generic pass-throughs.

When adding or refactoring an agent role:

- Add or update the role entry in `config.yaml`, including a `toolset` key that names
  an entry under `toolsets:`
- Create or update the corresponding prompt file under `orchestration/prompts/`
- Keep prompt paths flowing through `load_config()` path resolution instead of
  hardcoding them in factories
- Register the role's factory in `orchestration/agent_registry.py`
- Run `harness doctor` — it validates that agents, prompts, and toolsets resolve

Changing this pattern should be treated as an architecture change, not a local factory
cleanup. Update this note, the config-loading behavior, and the relevant tests together
if prompt ownership intentionally moves.

## Usage Guide

The harness is operated through the `harness` CLI, installed by `pip install -e .` from
the repo root. Every subcommand locates `config.yaml` by walking up from the current
directory, so the CLI works from anywhere inside the repository. The legacy
`python -m orchestration --plan-id <plan-id>` form still works and routes to
`harness run`; the Aspire AppHost uses it.

The CLI operates on a plan directory selected by `--plan-id`. It does **not** accept a
standalone `plan.md` file as executable input.

### Preflight

Check the local environment before dispatching work:

```bash
harness doctor
```

Resolve any FAIL rows (config, prompt, or toolset errors) before running. WARN rows are
contextual: `ollama` must pass for actual dispatch; `otlp` only matters when you want
traces in the Aspire dashboard.

### How To Run A Plan

1. Create a new plan directory under `local-delegation-framework/plans/{plan-id}/`.
1. Add three kinds of artifacts:
   - `plan.md` for the human-readable plan narrative
   - `status.json` for machine-readable task state
   - one or more task markdown files under `tasks/`, each with a sibling
     `{task-stem}.validation.md` evidence artifact (see Minimum Plan Shape below)
1. Make sure the task ID in each task file frontmatter exactly matches the task ID
   registered in `status.json`.
1. Start Ollama and ensure the configured model for the task's `agent` role is
   available locally (the Aspire AppHost automates this).
1. Run the next pending task from anywhere in the repo:

```bash
harness run --plan-id <plan-id>
```

The workflow selects the first eligible pending task, enforces the validation gate,
resolves wiki-link context, dispatches the configured agent, writes artifacts, moves
the task to `review`, and pauses at the review gate. The process then exits; the paused
state survives in a checkpoint under the plan's `.checkpoints/` directory, which is
disposable recovery state — the task files and `status.json` remain canonical.

After the run, inspect the plan directory:

- the task frontmatter and `status.json` should show the task at `review`
- `{task-stem}.resolved.md` should contain the resolved task body plus inlined context
- `{task-stem}.output.md` should contain the local model's final response
- `{task-stem}.trace.md` should contain run trace details such as streamed chunks,
  optional reasoning, or heartbeat lines

Check plan state at any time:

```bash
harness status --plan-id <plan-id>
```

Optional `harness run` flags:

- `--no-stream` disables live streaming and uses blocking mode instead
- `--show-reasoning` requests reasoning content from thinking-capable models, prints it
  in the terminal, and records it in the trace artifact
- `--heartbeat-seconds N` controls blocking-mode heartbeat frequency; the default is
  `15`

### Review Verdicts And Evals

Review `{task-stem}.output.md` against the task's acceptance criteria, then apply a
verdict:

```bash
harness run --plan-id <plan-id> --task-id <NNN> --verdict pass|revise|fail --feedback "..."
```

- `pass` moves the task to `done`
- `revise` moves the task back to `pending`; the next `harness run` retries it
- `fail` moves the task to `blocked`

Every verdict writes a `{task-stem}.feedback.md` sibling with `task_id`, `verdict`, and
an auto-incrementing `iteration`. The resume path uses the workflow checkpoint when one
exists and falls back to applying the verdict directly to the files when it does not —
the files are always canonical.

Optionally score a reviewed run:

```bash
harness eval --plan-id <plan-id> --task-id <NNN> --no-judge
```

Drop `--no-judge` to include the LLM judge. Eval writes `{task-stem}.eval.md` and
`{task-stem}.eval.json` siblings: deterministic checks (frontmatter schema, validation
evidence shape, artifact presence, wiki-link resolution, `files_touched` scope) plus a
binary judge verdict from the OpenAI-compatible endpoint configured under `eval.judge`
in `config.yaml` (Ollama's `/v1` endpoint by default).

### Interactive Debugging

```bash
harness devui --port 8080
```

DevUI serves the configured `dev` and `ux` agents for interactive testing. It is a
development-only surface: it binds localhost and is the only mode where `interactive`
toolset approval policies apply.

### Aspire And Local Model Setup

The Aspire AppHost starts Ollama with GPU support, persistent model storage, and Open
WebUI, then reads the agent models directly from `config.yaml`: it auto-pulls every
distinct model declared under `agents.<role>.model` and waits for all of them before
starting the orchestrator as a managed Python resource. No manual `ollama pull` step is
required, and the AppHost cannot drift from the config. The orchestrator resource runs
with OTLP trace export wired to the Aspire dashboard. The plan id it executes is
configurable via `Orchestrator:PlanId` in `apphost/appsettings.json` or the
`ORCHESTRATOR__PLANID` environment variable.

### Minimum Plan Shape

Use the plans README (`local-delegation-framework/plans/README.md`) as the structural
reference. A minimal runnable plan looks like this:

```text
local-delegation-framework/plans/smoke-your-initials-001/
  plan.md
  status.json
  tasks/
    001-your-task.md
    001-your-task.validation.md
```

Example `status.json`:

```json
{
  "plan_id": "smoke-your-initials-001",
  "tasks": {
    "001": "pending"
  }
}
```

Example task frontmatter:

```yaml
---
agent: dev
depends_on: []
files_touched: []
id: '001'
new_files_allowed: []
status: pending
title: Write a resolver smoke-test note
validated_refs:
- 'vault:data-model — task frontmatter schema confirmed (accessed 2026-06-10)'
---
```

Creating `plan.md` and a task file is not enough by itself:

- Task selection is driven by `status.json`, so a task will not run unless its ID
  appears there with an eligible `pending` state.
- The dispatch gate requires a non-empty `validated_refs` frontmatter list **and** a
  non-empty sibling `001-your-task.validation.md` evidence artifact, or the task is
  blocked before any agent runs. The validation skill
  (`.agents/skills/validation/SKILL.md`) defines the citation format and the evidence
  template.

### Manual Smoke Test

For a first manual run, prefer an output-only task in a fresh plan such as
`smoke-your-initials-001`. Ask the agent to produce a markdown note or proposal without
modifying repository files.

The safest first task shape is:

- `agent: dev`
- `files_touched: []`
- `new_files_allowed: []`
- one full-note wiki-link such as `[[data-model]]`
- one section-level wiki-link such as `[[api-contract#context-resolution-contract]]`
- `validated_refs` citations plus the sibling `.validation.md` evidence artifact

That combination exercises task loading, status-based selection, the validation gate,
vault note resolution, section extraction, agent dispatch, artifact writing, and the
review-gate pause without depending on file mutation.

The existing `plans/manual-smoke-001/` directory is an active dogfood plan and
`plans/harness-improvements/` hosts the harness's own improvement tasks. Use a new plan
ID for fresh smoke tests instead of resetting those directories.

### Failure Triage

- `No pending tasks` usually means `status.json` has no eligible `pending` task, task
  dependencies are unmet, or the task ID in frontmatter does not match the status
  entry.
- A task blocked at stage `validation_gate` means `validated_refs` or the sibling
  `.validation.md` evidence artifact is missing or malformed; author the evidence per
  the validation skill, then reset both status surfaces to `pending`.
- A task blocked at stage `agent_preflight` means the task names an unknown agent role
  or the role's config, prompt, or toolset does not resolve; run `harness doctor`.
- A task blocked at stage `context_resolution` means a wiki-link did not resolve; fix
  the link or add the missing note, then reset both status surfaces to `pending`.
- Missing `.resolved.md`, `.output.md`, or `.trace.md` means the dispatch path did not
  complete; read `{task-stem}.failure.md` for the failing stage, exception details, and
  recovery hint.
- A task sitting at `review` is not a failure — it is waiting for a verdict. Apply one
  with `harness run --plan-id <plan-id> --task-id <NNN> --verdict ...`.
- If a hard interruption leaves a task at `in_progress`, inspect the workspace first,
  then reset both the task frontmatter and `status.json` to `pending` only when it is
  safe to retry. The plan's `.checkpoints/` directory is disposable and safe to delete.
- Drift between task frontmatter and `status.json` is reconciled before task selection
  with precedence `done > blocked > review > in_progress > pending`; see
  [[api-contract#status-reconciliation]].

The orchestrator executes at most one eligible task per invocation. If multiple tasks
are pending, rerun `harness run` after the current task clears review.

## Token Budget Expectations

The current configuration sets a default token budget of 75000 for resolved task context. The current resolver uses a character-budget approximation of `token_budget * 4`, preserves the task body first, then drops trailing context blocks when the assembled prompt exceeds the cap.

Contributors should still write notes with concise sections and meaningful headings. Section-level links are live today, and smaller, well-structured notes make truncation behavior more predictable when prompts grow.

## Contributor Checklist

Before adding a new note here:

- Confirm it is reusable across more than one task or plan
- Choose a stable note name that works well in wiki-links
- Add headings that make section-level linking practical
- Keep the content specific enough to guide implementation work
- Avoid storing task-specific state that belongs in `plans/`
