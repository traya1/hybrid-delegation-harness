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
    subgraph plan["Phase 1 — Plan & Architect (manual, frontier)"]
        direction TB
        F["Developer + most performant<br/>frontier model of choice<br/>(strong reasoning + multimodal)"]
        P["plan.md + tasks/*.md<br/>with [[wiki-links]]"]
        F --> P
    end

    subgraph execute["Phase 2 — Execute (automated, local)"]
        direction TB
        O["Orchestrator<br/>(python -m orchestration)"]
        R["Resolve wiki-links<br/>+ token budget"]
        L["Local model via Ollama<br/>(configured dev/ux roles)"]
        A["Hard-copy artifacts:<br/>.resolved.md / .output.md<br/>.trace.md / .failure.md"]
        O --> R --> L --> A
    end

    subgraph review["Phase 3 — Review (manual, frontier)"]
        direction TB
        V["Frontier review<br/>vs acceptance criteria"]
        D{"Verdict"}
        V --> D
    end

    P -->|status.json| O
    A -->|status: review| V
    D -->|pass| DONE["status: done"]
    D -->|revise| O

    A -.->|future direction| OBS["Scalable observability<br/>Log Analytics / local dashboards"]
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

These on-disk "hard copies" make each run inspectable and reviewable without any external service.
They are deliberately a starting point: the same trace and output records are intended to feed a
**scalable observability platform** — for example Log Analytics or a local developer dashboard — once the
loop grows beyond single-task, local runs. That export path is **direction**; today's exported
runtime is the Python CLI plus local Ollama configuration, not a telemetry pipeline.
See [[data-model#task-artifacts]] for the artifact schema.

### Pillar 4 — Frontmatter as Portable Records (built today; database layer is direction)

Task and feedback files use YAML frontmatter to model record-like metadata — `id`, `title`,
`status`, `agent`, `depends_on`, `files_touched`, `new_files_allowed` for tasks, and `task_id`,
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

For plan layout and operator workflow, see [../plans/README.md](../plans/README.md) and [../../docs/OPERATIONS.md](../../docs/OPERATIONS.md).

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

This staged export includes a narrow but runnable vault-to-agent loop. The current implementation processes one eligible task per invocation, resolves first-order wiki-links from the task body, dispatches to a configured local Ollama-backed agent, and writes artifacts back into the selected plan directory.

Present in this staged export:

- Agent configuration in `config.yaml`, with configurable local model names and a default token budget of `75000`; see [[data-model#agent-role-mapping]]
- Pydantic models for tasks, feedback, and plan status, including task body storage for resolved prompt assembly; see [[data-model]]
- Config loading that resolves vault, plan, and prompt paths from `config.yaml`
- Task file and `status.json` I/O for selecting the next eligible pending task; see [[api-contract#task-status-io]]
- Wiki-link resolution for `[[note]]` and `[[note#heading-slug]]` references, with section extraction and budget-based truncation reporting; see [[api-contract#context-resolution-contract]]
- A one-task orchestration loop that writes `.resolved.md`, `.output.md`, and `.trace.md` sibling artifacts, advances successful work to `review`, and writes `.failure.md` plus `blocked` status when setup or execution fails; see [[data-model#task-artifacts]]
- Agent Framework and Ollama agent factories wired from prompt files on disk
- Prompt files for dev and UX agents

Still scaffolded or stubbed:

- Git branch, scope validation, and commit automation
- Feedback-file integration into the execution loop
- Review-context packaging for frontier review
- Retry policy beyond a single dispatch attempt; `max_retries` exists in `config.yaml` but is not yet read by the execution loop

Treat this vault as live reusable source material for the current prompt-assembly flow, while keeping in mind that git automation and review packaging are still deferred.

## Agent Prompt Configuration Pattern

Agent system prompts are config-driven. The agent entries in `config.yaml` define the runtime role configuration, including the model, temperature, and `system_prompt_path`. The prompt text itself lives in markdown files under `orchestration/prompts/`. For the current role-to-model-to-prompt mapping, see [[data-model#agent-role-mapping]].

The runtime flow is:

1. `orchestration.config.load_config()` reads `config.yaml`.
1. For each agent section, the config loader resolves `system_prompt_path` relative to the config file directory and stores the resolved path back into the agent config.
1. `orchestration.orchestrator.run()` reads the task's `agent` role, retrieves that role's agent config with `get_agent_config()`, and dispatches to the matching factory from `_agent_factories()`.
1. The role factory, such as `orchestration/agents/dev_agent.py` or `orchestration/agents/ux_agent.py`, reads `agent_config["system_prompt_path"]` from disk and passes the file contents as `instructions` to the Agent Framework client.

The factory is therefore not the source of truth for system prompts in this repository. Even though `instructions=` is passed inside the factory, prompt selection is owned by `config.yaml` and prompt content is owned by the markdown file referenced by `system_prompt_path`.

When adding or refactoring an agent role:

- Add or update the role entry in `config.yaml`
- Create or update the corresponding prompt file under `orchestration/prompts/`
- Keep prompt paths flowing through `load_config()` path resolution instead of hardcoding them in factories
- Keep factories generic unless the role needs behavior beyond model and prompt selection

Changing this pattern should be treated as an architecture change, not a local factory cleanup. Update this note, the config-loading behavior, and the relevant tests together if prompt ownership intentionally moves.

## Setup And Workflow Pointers

- For repo setup and CLI usage, see [../../README.md](../../README.md) and [../../docs/OPERATIONS.md](../../docs/OPERATIONS.md).
- For the expected plan layout, task frontmatter, and generated task artifacts, see [../plans/README.md](../plans/README.md).
- Open `local-delegation-framework/` as the Obsidian vault root so `vault/` and `plans/` remain siblings.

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
