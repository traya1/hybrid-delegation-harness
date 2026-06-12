---
name: harness
description: Operate the Hybrid Delegation Harness end-to-end — author a dogfood task, dispatch it to a local agent, review the output, apply a verdict, and evaluate the run. Wraps the `harness` CLI (subcommands run, status, devui, eval, doctor); never reimplements orchestration logic. Use for prompts like "run the next harness task", "check plan status", "review and pass task NNN", or "evaluate that run". Sub-workflows: the create-new-task skill authors task files; the review-dogfood skill reviews output scope-locked to one plan.
---

# Operate the harness

The harness coordinates frontier planning, local agent execution, and review through
file contracts (`plan.md`, `tasks/*.md`, `status.json`). This skill wraps the `harness`
CLI — if the CLI cannot do something, the CLI grows first; this skill never bypasses it.

`harness` is installed by `pip install -e .` (console script). `python -m orchestration`
is the equivalent module form (the AppHost uses it).

## The loop

```text
author task → run → (review gate pauses) → review → verdict → eval → next task
```

### 0. Preflight

```text
harness doctor
```

Resolve any FAIL rows before dispatching (config/prompt/toolset errors). WARN rows are
contextual: `ollama` must be PASS for actual dispatch; `obsidian` only matters for the
obsidian skill; `otlp` only matters when you want traces in the Aspire dashboard.

### 1. Author a task

Use the **create-new-task** skill (`.agents/skills/create-new-task/`). Non-negotiables it
enforces: next free `NNN` id, frontmatter shape, `status: pending`, registration in
`status.json` — and since WS0, every new task needs `validated_refs` frontmatter plus a
sibling `NNN-<task>.validation.md` evidence artifact authored per the **validation**
skill. Tasks without evidence are refused dispatch (blocked + `.failure.md`).

### 2. Run the next pending task

```text
harness run --plan-id <plan-id> [--no-stream] [--show-reasoning]
```

One task per invocation. The workflow selects the first eligible pending task, resolves
wiki-link context, dispatches the configured agent, writes `.resolved.md` / `.output.md`
/ `.trace.md`, moves the task to `review`, and **pauses at the review gate** (a
checkpoint persists under the plan's `.checkpoints/`; it is disposable recovery state).

If the run reports a blocked task, read the `.failure.md` artifact; fix and reset the
task to `pending` (both frontmatter and status.json) only if safe to retry.

### 3. Check state

```text
harness status [--plan-id <plan-id>]
```

### 4. Review the output

Use the **review-dogfood** skill (`.agents/skills/review-dogfood/`) — scope-locked,
read-only review of that plan's `.output.md` against its own spec.

### 5. Apply the verdict

```text
harness run --plan-id <plan-id> --task-id <NNN> --verdict pass|revise|fail [--feedback "..."]
```

- `pass` → task `done`
- `revise` → task back to `pending` with `.feedback.md` (iteration increments)
- `fail` → task `blocked`

This resumes the paused workflow when a checkpoint exists and applies the verdict
directly to the files when it does not — files are always canonical.

### 6. Evaluate the run (optional but encouraged)

```text
harness eval --plan-id <plan-id> --task-id <NNN> [--no-judge]
```

Writes `NNN-<task>.eval.md` / `.eval.json`: deterministic checks (schema, evidence,
artifacts, links, scope) plus a binary LLM judge verdict from the local
OpenAI-compatible endpoint configured under `eval.judge` in `config.yaml`.

### Interactive debugging

```text
harness devui [--port 8080]
```

DevUI is dev-only; it binds localhost and is the only surface where `interactive`
toolset approval policies apply.

## Hard rules

- Never edit `status.json` and task frontmatter inconsistently — when in doubt, let the
  orchestrator's reconcile pass self-heal, or change both together.
- `local-delegation-framework/plans/` is written only by the orchestrator and the
  create-new-task workflow.
- Validate before you execute (AGENTS.md §1); the dispatch gate enforces it.
