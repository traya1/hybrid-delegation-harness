---
name: validation
description: Perform and record validate-before-execute evidence for any harness or chat agent task. Defines which authoritative sources to consult per topic (Microsoft Learn MCP, Context7, repo skills, vault notes), the citation format with source and access date, and the two required evidence surfaces — the validated_refs frontmatter list and the sibling NNN-<task>.validation.md artifact. Use BEFORE implementing any task in this repository; the orchestrator refuses dispatch when evidence is missing or malformed.
---

# Validation: validate-before-execute evidence

Every agent identity in this repository — chat agents and orchestrator-dispatched local
agents — must validate intended work against authoritative sources **before** executing
it, and must record the evidence so machines can gate on it and humans can review it.

## When this skill applies

- Authoring a new task file (`create-new-task` workflow): produce the evidence with the task.
- Executing a task: confirm evidence exists and is current before writing code.
- Any work touching an external API, package, CLI, or framework behaviour.

## 1. Choose sources by topic

| Topic | Source (in priority order) |
| --- | --- |
| Microsoft Agent Framework (agents, workflows, DevUI, observability) | Microsoft Learn MCP (`https://learn.microsoft.com/api/mcp`); Context7 `/microsoft/agent-framework` |
| Aspire AppHost / hosting integrations | `aspire` skill; Microsoft Learn MCP |
| Pinned .NET package API surfaces | `dotnet-inspect` skill (query the exact pinned version) |
| Any other library / framework / SDK / CLI | Context7 (resolve library ID first) |
| Repo contracts and conventions | Vault notes: `api-contract`, `data-model`, plan-local ADRs |

Prefer the source that can answer for the **pinned version** in use. If sources disagree,
record the disagreement and resolve it in the task body before executing.

## 2. Citation format

Each citation is a single line:

```text
<source-id>: <locator> — <what was verified> (accessed YYYY-MM-DD)
```

- `source-id`: `learn-mcp`, `context7`, `skill:<name>`, `vault:<note>`, or `web:<domain>`.
- `locator`: URL, Context7 library ID, skill path, or note name.
- Always include the access date — preview APIs (`_harness`, Toolboxes, DevUI) churn fast.
  Evidence older than 30 days for experimental/preview surfaces is stale; re-verify.

Examples:

```text
learn-mcp: https://learn.microsoft.com/agent-framework/agents/observability — configure_otel_providers reads OTEL_EXPORTER_OTLP_* env vars (accessed 2026-06-10)
context7: /microsoft/agent-framework — OllamaChatClient(model=...) constructor kwarg (accessed 2026-06-10)
skill:dotnet-inspect: Aspire.Hosting.Python 13.2.2 — AddPythonModule(name, projectDir, executable) exists (accessed 2026-06-10)
```

## 3. Record evidence on both surfaces

**Surface A — task frontmatter.** Add `validated_refs` as a YAML list of citation strings:

```yaml
---
agent: dev
id: '002'
status: pending
title: Wire OTel exporters
validated_refs:
- 'learn-mcp: https://learn.microsoft.com/agent-framework/agents/observability — env var names (accessed 2026-06-10)'
- 'context7: /microsoft/agent-framework — configure_otel_providers signature (accessed 2026-06-10)'
---
```

**Surface B — sibling artifact.** Create `NNN-<task>.validation.md` next to the task file:

```markdown
# Validation Evidence — <task id>: <task title>

**Validated:** YYYY-MM-DD
**Validated by:** <agent identity, e.g. copilot-chat / claude / dev>

## Sources

### <citation line 1>
What was checked, what the source says, and how it supports (or changed) the planned
approach. Quote exact API names and versions.

### <citation line 2>
...

## Conclusions

- The planned approach is valid because ...
- Open risks / things the sources could not confirm: ...
```

Both surfaces are **required**. The orchestrator's dispatch gate checks presence and
shape (non-empty `validated_refs` list of strings; non-empty `.validation.md` sibling)
and refuses dispatch with a `.failure.md` artifact when either is missing. The gate does
not judge semantic quality — human review does.

## 4. Freshness and re-validation

- Re-validate when a task is retried after a `revise` verdict that questioned the approach.
- Re-validate after any dependency upgrade that touches cited APIs.
- Stale evidence (see 30-day rule above) is treated as missing by reviewers, even though
  the machine gate will pass it.
