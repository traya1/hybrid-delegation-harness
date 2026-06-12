# ADR-002: Rebuild the Orchestrator Run Loop on the MAF Functional Workflow API

**Status:** accepted (2026-06-10)
**Decision drivers:** [[Orchestration-Platform-plan-001]] WS2, [[api-contract]], [[data-model]], [[package-pinning]]
**Supersedes:** the bespoke sequential loop in `orchestration/orchestrator.py` as the run-loop mechanism (the file contracts it implements are unchanged).

## Context

The harness run loop (select task → resolve context → dispatch agent → write artifacts → review) was a hand-rolled async function. WS2 of the harness-improvements plan calls for rebuilding it as a Microsoft Agent Framework workflow without changing the file-based contracts. Two API styles exist in `agent-framework` 1.8.1 (verified against the installed package on 2026-06-10):

- **Functional API** (`@workflow` / `@step`, `agent_framework._workflows._functional`) — experimental (`ExperimentalFeature.FUNCTIONAL_WORKFLOWS`). Native Python control flow; per-step result caching with deterministic replay; HITL via `RunContext.request_info()` (raises internal `WorkflowInterrupted`, surfaces a pending-request event, resumes via `run(responses={request_id: value})`); checkpoint restore via `run(checkpoint_id=..., checkpoint_storage=...)`, combinable with `responses` in a single call.
- **Graph API** (`WorkflowBuilder`, `Executor`, `@handler`) — typed edges, superstep execution, checkpoint-at-superstep, `RequestInfoMixin`/`@response_handler` for HITL. Run states include `IDLE_WITH_PENDING_REQUESTS`.

Verified API facts this decision relies on (all confirmed by inspection of the installed build):

- `@workflow(name=..., checkpoint_storage=...)` exists; storage can also be supplied per-run: `run(message=..., checkpoint_storage=...)`.
- `RunContext.request_info(request_data, response_type, request_id=...)` accepts an explicit, stable `request_id` — we use `review:<task-id>`, so resuming never requires discovering generated IDs.
- `run(responses=...)` validates that supplied responses answer currently-pending requests; cross-process resume goes through `run(checkpoint_id=..., responses=...)`.
- On resume the workflow function **re-executes from the top** with `@step` results served from a deterministic cache (`(step_name, call_index)` keys) — side-effectful steps run exactly once per run.
- `FileCheckpointStorage` is exported at top level.
- `RequestInfoEvent` is **not** a top-level export in 1.8.1 (the Learn docs' graph-API HITL naming does not map 1:1 onto this build); pending requests surface through `WorkflowRunResult.get_request_info_events()`.

## Decision

**Use the functional API.** The run loop is a strictly sequential pipeline with one human gate; it does not need typed fan-out edges or superstep semantics. Native control flow keeps the loop readable, and per-step caching gives exactly the replay semantics the review gate needs (task selection is a cached step, so a resumed run cannot re-select a different task). If fan-out emerges (parallel task dispatch, multi-agent races), revisit with the graph API — the step bodies are plain functions and would port.

### Pipeline shape

```text
@workflow run_task_workflow(plan_id)
  ├─ step: select_task        — load status.json, reconcile drift, next_pending,
  │                              validation gate + agent preflight (refusals end the run)
  ├─ step: resolve_context    — wiki-link resolution, write .resolved.md
  ├─ step: dispatch_agent     — build agent, invoke, write .output.md / .trace.md,
  │                              transition → review
  ├─ gate: ctx.request_info(ReviewRequest, request_id="review:<task-id>")
  │                            — workflow pauses; process exits; checkpoint on disk
  └─ step: finalize_task      — apply verdict: pass→done, revise→pending+feedback,
                                 fail→blocked; write .feedback.md
```

### Two sources of truth, resolved

`status.json` and task frontmatter remain **canonical**. Checkpoints (stored under `<plan_dir>/.checkpoints/`) are recovery mechanics only:

- Every state transition is written to the files *by the steps themselves*, before any checkpoint captures it.
- `apply_verdict` works **with or without** a checkpoint: when the checkpoint exists, the workflow resumes through the gate; when it is missing or stale, the same finalize logic is applied directly to the files. Deleting `.checkpoints/` is always safe.
- The reconcile pass continues to trust files over any runtime state.

### Harness provider mapping (from the plan's Phase B homework)

Verified locations in 1.8.1: `AgentModeProvider` and `CompactionProvider` live in `agent_framework._harness`; `SkillsProvider` is a top-level export.

| Provider | Use in this harness |
| --- | --- |
| `SkillsProvider` | Adopt later for loading `.agents/skills/` into harness agents (WS3/WS5 follow-up). |
| `AgentModeProvider` | Not adopted now — plan/execute modes belong to the chat tier; the task file already fixes the local agent's plan. |
| `CompactionProvider` | Not adopted now — single-task contexts are budgeted by the resolver (`default_token_budget`). |
| `TodoProvider` | **Never** as task store — task files are the contract; in-session todos must not shadow them. |

## Consequences

- The entire experimental import surface is isolated in `orchestration/workflow.py` (same isolation rule as `orchestration/observability.py`; see [[package-pinning]]).
- `python -m orchestration --plan-id X` keeps its exact behaviour (the AppHost contract); it now executes the workflow. `--verdict` (with `--task-id`) resumes through the review gate or applies the verdict file-directly as fallback.
- Kill/resume: a run killed mid-dispatch resumes from the last checkpoint with `run(checkpoint_id=...)`; a run paused at review resumes with `responses={"review:<id>": verdict}`.
- DevUI renders functional workflows; the rebuilt loop is visually debuggable there.
- `review_agent.py` (WS7 defect 3): the review gate makes the frontier/human the reviewer through `request_info`; the stub file is retired rather than promoted to an agent role.
- Risk: `FUNCTIONAL_WORKFLOWS` is experimental — exact pins per [[package-pinning]], and replay determinism must be respected (no un-cached side effects in the workflow body itself; side effects only inside `@step` functions).
