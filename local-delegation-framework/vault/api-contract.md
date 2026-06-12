# API Contract

This note defines the current contract surface for the local delegation framework. It is intended to be linked from task specifications as [[api-contract]] and read alongside [[ADR-001-vault-context-assembly]], [[vault/README]], and [[data-model]].

The term API in this note refers to the file-based interfaces between planning, execution, and review. It does not describe a network or HTTP API.

## Purpose And Scope

This note makes the follow-on specification work from [[ADR-001-vault-context-assembly]] concrete.

It defines the current contract for:

- task, feedback, and status artifacts under `plans/`
- reusable notes under `vault/`
- agent role configuration in `config.yaml`
- context assembly in `orchestration/context_resolver.py`
- task dispatch, validation, and review packaging in the orchestration layer

This note does not define:

- a database schema
- a network API
- multi-user vault organization
- agent-internal prompt design beyond the contract inputs and outputs

The contract is file-based first. If a later database-backed layer is introduced, it should adapt to the field names, enum values, note names, and heading anchors defined here rather than forcing churn in markdown authoring.

## Endpoints

This section preserves the existing `[[api-contract#endpoints]]` target already referenced by `PRD.md`.

In this repository, an endpoint is a stable handoff boundary between producers and consumers in the file-based workflow.

| Endpoint | Producer | Consumer | Contract Surface |
| --- | --- | --- | --- |
| Task file | Frontier planning workflow | Orchestrator and local agent | Markdown body plus task frontmatter defined in [[data-model#task-frontmatter-mapping]] |
| Feedback file | Review gate (`--verdict` resume) | Orchestrator and next execution attempt | Markdown body plus feedback frontmatter defined in [[data-model#review-and-feedback-model]] |
| `status.json` | Orchestrator | Orchestrator and human operator | Machine-readable plan state matching `PlanStatus` in [[data-model]] |
| Vault note | Human author | Task author, context resolver, and future persistence layer | Stable note name, stable heading anchors, reusable markdown content |
| Context resolver | Orchestrator | Local agent runtime | `task_path`, `vault_path`, `token_budget` in; resolved prompt and resolution report out |
| Agent dispatch | Orchestrator | Specialized local agent | Task metadata, resolved context, role config, and retry budget in; scoped workspace changes or execution failure out |
| Review gate | Workflow run (`ctx.request_info`, request id `review:<task-id>`) | Frontier review workflow / human operator | Pause at `review` status with a checkpoint under `<plan_dir>/.checkpoints/`; resume via `python -m orchestration --plan-id <id> --task-id <NNN> --verdict pass\|revise\|fail`. Checkpoints are disposable recovery state — the files stay canonical, and a verdict applies file-direct when no checkpoint exists. |

## Foundation-Stage Vault Layout

The flat vault is intentional for the current foundation stage of the project.

This platform is being built first as a local, single-developer system. At this stage, a flat markdown structure is preferred because it keeps note names short, keeps wiki-links stable, and makes direct browsing faster than maintaining folder taxonomy that the project does not yet need.

This choice also supports the future database-inclusive direction described in [[data-model]]. Stable note names, heading anchors, and frontmatter keys reduce transformation work later because persisted records can map to existing markdown identifiers instead of forcing a rename pass across tasks, vault notes, and historical links.

If the vault later becomes difficult to browse, layout changes should be handled by a later ADR instead of being introduced piecemeal through individual note moves.

## Canonical Schemas

The authoritative schema definitions remain in [[data-model]] and `orchestration/models.py`. This note defines how those schemas participate in the operational contract.

### Task Metadata

Task frontmatter must preserve these keys exactly:

- `id`
- `title`
- `status`
- `agent`
- `depends_on`
- `files_touched`
- `new_files_allowed`
- `validated_refs`

Normative rules:

- `id` must remain a zero-padded string so filenames, markdown references, and future persisted identifiers stay aligned.
- `status` must use one of `pending`, `in_progress`, `review`, `done`, or `blocked`.
- `agent` must match a configured role in `config.yaml`.
- `files_touched` must list repo-relative file paths.
- `new_files_allowed` must list repo-relative directory paths where new files may be created.
- `validated_refs` must be a non-empty list of citation strings in the form `<source-id>: <locator> — <claim> (accessed YYYY-MM-DD)`; see the validation skill (`.agents/skills/validation/SKILL.md`). A matching non-empty `NNN-<task>.validation.md` sibling artifact is required alongside it — the orchestrator's `validation_gate` preflight stage refuses dispatch and writes a `.failure.md` artifact when either surface is missing or malformed.
- Repo-relative paths should use forward slashes so the same value round-trips across markdown, Python models, and future records without OS-specific rewriting.

### Feedback Metadata

Feedback frontmatter must preserve these keys exactly:

- `task_id`
- `verdict`
- `iteration`

Normative rules:

- `task_id` must match the owning task `id` exactly.
- `verdict` must use one of `pass`, `revise`, or `fail`.
- `iteration` starts at `1` and increments by `1` on each `revise` loop.

### Plan Status Metadata

`status.json` is the machine-readable plan state and must stay aligned with `PlanStatus`.

- `plan_id` is the stable identifier for the plan.
- `tasks` is a mapping of task ID to task status using the same lowercase enum literals defined above.

### Toolset Registry

Implemented in `orchestration/toolsets.py` (WS3). Agent identities reference named toolsets declared under the top-level `toolsets:` mapping in `config.yaml`; the agent's `toolset` key selects one. Composition is config-only — code changes are never required to add or remove a tool from an identity.

- `approval_policy` must be one of `auto_approve`, `deny`, or `interactive`. `interactive` degrades to `deny` outside DevUI (`ORCHESTRATOR_MODE != devui`), and destructive shell patterns (`rm`, `git push`, `--force`, …) are refused under every policy.
- `buckets` lists capability buckets: `files`, `git`, `shell`, `vault` are implemented locally; `web` and `db` are declared placeholders that resolve to no tools.
- `mcp_servers` entries (`name`, `url`, `enabled`) attach additional MCP endpoints.
- Every resolved toolset implicitly includes the mandatory validation MCPs (Microsoft Learn, Context7) so unattended agents can satisfy the validate-before-execute policy; they cannot be configured out.
- `type: foundry_toolbox` is reserved for the future Foundry Toolbox hop and is rejected until supported.

### Task Status IO

Implemented today in `orchestration/task_io.py`.

`status.json` drives executable task selection. A primary task file is not eligible to run unless its task ID appears in `status.json` with status `pending`, and every dependency listed in its frontmatter is marked `done` in that same status file.

Task selection is deterministic:

- task IDs registered in `status.json` are considered in sorted order
- only primary task files matching the task ID are executable
- sibling artifacts with `.failure.md`, `.feedback.md`, `.output.md`, `.resolved.md`, `.trace.md`, or `.validation.md` suffixes are ignored during primary task discovery; see [[data-model#task-artifacts]]
- each orchestrator invocation selects at most one eligible pending task

The task file frontmatter and `status.json` are both persisted during transitions. The orchestrator writes task frontmatter first, then `status.json`, so any partial-write drift can be reconciled on the next run.

### Status Reconciliation

Implemented today by `reconcile_plan_status(plan_dir, status)` in `orchestration/task_io.py` and called before the orchestrator selects the next task.

When a task's frontmatter status and `status.json` disagree, the more advanced status wins according to this precedence:

```text
done > blocked > review > in_progress > pending
```

This reconciliation is intentionally conservative:

- `done` wins so a manually completed task can stay complete
- `blocked` wins over non-`done` states because it signals manual intervention
- both the primary task file and `status.json` are rewritten when needed so the next read sees a consistent plan state

This behavior explains why a successful local execution normally stops at `review`, while a human or review workflow may later promote the same task to `done` without confusing future orchestrator runs.

### Execution Failure Recovery

When a task is selected but cannot safely reach `review`, the orchestrator uses
`blocked` as the durable failure state. This includes agent preflight failures
such as a missing configured prompt file, context resolution failures, agent
construction failures, model invocation failures, and artifact-write failures.

For each such failure, the orchestrator writes a sibling `.failure.md` artifact
next to the primary task file. The artifact records:

- task ID
- failure stage
- UTC timestamp
- exception type
- exception message
- recovery hint

The CLI does not automatically reset failed or interrupted tasks to `pending`.
Before retrying, the operator must inspect `.failure.md`, inspect any generated
artifacts or working-tree changes, fix the root cause, and then reset both the
task frontmatter and `status.json` to `pending` only when a retry is safe.

A hard process exit may still leave both task surfaces at `in_progress` before
the orchestrator can persist a `.failure.md` file. In that case, a later CLI run
prints the `in_progress` task as needing attention instead of reporting only a
clean no-pending state. The same manual inspection and reset rule applies.

## Context Resolution Contract

The resolver seam is currently represented by `resolve_task_context(task_path, vault_path, token_budget) -> tuple[str, ResolutionReport]` in `orchestration/context_resolver.py`. The logical contract is broader than that return shape and includes the following behavior.

### Inputs

| Input | Meaning |
| --- | --- |
| `task_path` | Path to the task markdown file under `plans/` |
| `vault_path` | Root path for reusable notes under `vault/` |
| `token_budget` | Maximum prompt budget for assembled context; defaults to the configured budget in `config.yaml` |
| sibling feedback file | Optional logical input derived from `task_path` when a `.feedback.md` file exists for the same task |

### Resolution Rules

1. Parse task frontmatter separately from the markdown body.
2. Parse the latest sibling feedback frontmatter separately from the feedback body when a feedback file exists.
3. Resolve only first-order wiki-links found directly in the task body and latest feedback body.
4. Support `[[note-name]]` and `[[note-name#heading-slug]]` references.
5. Resolve notes by filename stem within the flat vault root.
6. Resolve heading targets by stable heading slug, not by inferred surrounding context.
7. Do not recursively expand wiki-links that appear inside inlined vault content during this contract phase.
8. Preserve source order within each assembled block so prompt construction is deterministic.

First-order-only resolution is intentional. It keeps prompt assembly deterministic, avoids accidental recursion, and reduces the gap between markdown authoring and later persisted representations.

### Prioritization And Truncation

When assembled context exceeds the token budget, the resolver must prioritize blocks in this order:

1. Specification
2. Constraints
3. Acceptance criteria
4. Feedback from a prior iteration
5. Referenced documents
6. Context

Normative truncation behavior:

- Lower-priority blocks are dropped before higher-priority blocks are shortened.
- Referenced document blocks are dropped or tail-truncated deterministically in source order.
- If a retained block still exceeds the remaining budget, truncate the tail of that block and mark it as truncated.
- Do not replace dropped content with model-generated summaries inside the contract path.

### Outputs

Context assembly produces two logical outputs:

- `resolved_context`: a self-contained markdown prompt body ready for agent execution
- `resolution_report`: a machine-readable record containing at least the resolved links, omitted links, truncation decisions, token budget used, and any contract failures

The implementation may represent the report in Python objects, JSON, or another structured form, but those fields must remain recoverable.

### Failure Handling

The following are hard pre-dispatch failures:

- referenced note does not exist under `vault/`
- referenced heading slug does not exist in the target note
- task or feedback frontmatter cannot be parsed into the canonical schema
- `token_budget` is missing or not positive

On a hard pre-dispatch failure:

- the orchestrator must not dispatch the task to an agent
- the task must not advance to `review`
- the failure must be captured in the resolution report or equivalent diagnostic output

## Agent Dispatch Contract

Agent dispatch is controlled by task metadata, resolved context, and role configuration in `config.yaml`.

### Preconditions

The orchestrator may dispatch a task only when all of the following are true:

- the task status is `pending`
- every task listed in `depends_on` is `done`
- the configured agent role exists in `config.yaml`
- context resolution has completed without hard failure
- a task branch has been created successfully when automatic branching is enabled

### Agent Input Packet

Each execution attempt must receive at least:

- the parsed `Task` metadata
- the resolved task context
- the configured agent role name
- the configured model name
- the configured temperature
- the applicable retry budget from `orchestration.max_retries`

### Execution Outcomes

An execution attempt may end in one of three states:

- `success`: the agent produces an in-scope working tree change set that can proceed to validation
- `runtime_failure`: the agent runtime fails, times out, or returns an unusable result
- `contract_failure`: the task definition or configuration is invalid for dispatch

Normative retry behavior:

- `runtime_failure` may be retried up to `orchestration.max_retries`
- `contract_failure` is non-retryable until a human corrects the underlying input
- if retries are exhausted, the task moves to `blocked`

Success without a usable change set should be treated as a runtime failure rather than silently advancing the task.

## Git And File-Scope Validation Contract

Git operations and scope validation are the guardrails that keep automation bounded to the task contract.

### Branch And Commit Naming

- Task branches use `git.branch_prefix` from `config.yaml` and the pattern `task/{id}-{slug}`.
- Task commit messages use `git.commit_prefix` from `config.yaml` and should follow the pattern `feat(task-{id}): {title}` unless the configured prefix changes.

### Scope Rules

- Existing files may be modified or deleted only if they appear in `files_touched`.
- New files may be created only under directories listed in `new_files_allowed`.
- A path outside the declared scope is a contract violation even if the change is small or obviously related.
- Path comparisons are performed against repo-relative paths.

### Validation Outcome

Before commit, the orchestrator must compare the actual change set to the declared scope.

If violations are found:

- the orchestrator must not auto-commit the change set
- the violation list must be recorded as structured diagnostics
- the task moves to `blocked` for manual correction or replanning

Automatic cleanup of out-of-scope changes is not part of the current contract. Failing safely is preferred to destructive rollback.

## Review And Feedback Contract

The review path packages execution output for a frontier review workflow and captures the result in a sibling feedback file.

### Review Package Inputs

The review package must include:

- the original task file
- the final scoped diff for the task branch
- the task acceptance criteria
- the latest feedback file when the task is being revised

### Feedback File Boundary

Each task has one feedback note stored adjacent to the task file using the `.feedback.md` suffix.

The feedback file frontmatter is normative and must match the canonical schema. The markdown body remains human-authored review guidance, but it should preserve stable headings so later parsing can be added without rewriting historical notes.

### Verdict Effects

- `pass` moves the task to `done`
- `revise` returns the task to `pending`, increments `iteration`, and makes the latest feedback part of the next execution context
- `fail` moves the task to `blocked`

## Recommended Markdown Structure

Frontmatter is the machine-readable contract. Body headings are recommended conventions that support deterministic context assembly and future persistence alignment.

### Task Body Headings

Task files should prefer this section order:

1. `## Context`
2. `## Specification`
3. `## Reference`
4. `## Constraints`
5. `## Acceptance Criteria`

This order keeps human readability high while allowing the resolver to apply the prioritization rules above without guessing where critical content lives.

### Feedback Body Headings

Feedback files should prefer:

1. `## Issues`
2. `## Required Changes`

These headings are recommended rather than required, but they should remain stable unless a later schema note replaces them with a stricter structure.

## Persistence Alignment

The future state may include database records or other persisted representations. That future layer should be additive to the markdown contract, not a replacement for it.

To minimize future transformation work:

- frontmatter keys remain the canonical field names
- enum literals remain lowercase and stable
- task IDs remain zero-padded strings
- repo-relative file scope paths remain stable and slash-normalized
- vault note names remain stable link targets
- heading anchors remain stable slugs that can be stored as durable section identifiers

Any future persistence layer should be able to round-trip the original markdown artifact without losing frontmatter values, section order, or wiki-link targets.

## Explicit Boundaries

This note intentionally leaves the following out of scope:

- database table design
- search or indexing infrastructure
- multi-user vault governance
- recursive wiki-link expansion beyond first-order references
- agent prompt wording inside role-specific prompt files

## References

- Governing ADR: [[ADR-001-vault-context-assembly]]
- Vault authoring rules: [[vault/README]]
- Canonical schema reference: [[data-model]]
- Workflow source: `PRD.md`
- Resolver seam: `orchestration/context_resolver.py`
- Orchestrator seam: `orchestration/orchestrator.py`
- Model definitions: `orchestration/models.py`
- Git operations seam: `orchestration/git_ops.py`
- Current configuration: `config.yaml`

## Referenced By

- [[sample-001/tasks/001-propose-task-io-note]] — smoke-test task that links the context-resolution-contract section of this note
