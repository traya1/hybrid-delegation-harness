# AGENTS.md — Canonical Agent Instructions

These instructions bind **every** agent identity working in this repository: chat agents
(GitHub Copilot, Claude) and harness agents (orchestrator-dispatched local models) alike.

## 1. Validate before you execute (non-negotiable)

Before implementing any task, validate the intended work against authoritative sources and
**record the evidence**. Unvalidated work is refused dispatch by the orchestrator and will
fail review.

| Topic | Authoritative source |
| --- | --- |
| Microsoft Agent Framework, DevUI, Workflows | Microsoft Learn MCP (`https://learn.microsoft.com/api/mcp`), Context7 `/microsoft/agent-framework` |
| Aspire AppHost, hosting integrations | `aspire` skill (`.agents/skills/aspire/`), Microsoft Learn MCP |
| .NET package APIs (pinned versions) | `dotnet-inspect` skill (`.agents/skills/dotnet-inspect/`) |
| Any other library, framework, CLI, or SDK | Context7 MCP (resolve the library ID, then query docs) |
| Repo conventions, contracts, data model | `local-delegation-framework/vault/` notes ([[api-contract]], [[data-model]]) |

How to perform and record validation is defined by the **validation skill**:
`.agents/skills/validation/SKILL.md`. In short:

- Every citation records **source and date** — preview APIs churn fast.
- Task files carry a `validated_refs` frontmatter list **and** a sibling
  `NNN-<task>.validation.md` evidence artifact. Both are required; the orchestrator
  refuses dispatch when either is missing or malformed.

## 2. File-based contracts are canonical

- `plan.md` / `tasks/*.md` / `status.json` are the integration layer and the canonical
  state. Runtime mechanics (workflow checkpoints, in-session todos) never override them.
- Task frontmatter is extended **additively only** — never rename or repurpose fields.
  Document every addition in [[data-model]] and [[api-contract]].
- `local-delegation-framework/plans/` is reserved for orchestration execution artifacts.
  Only the `create-new-task` workflow writes new files there. Reusable reference notes
  belong in `local-delegation-framework/vault/`.

## 3. Vault link conventions

- The Obsidian vault root is `local-delegation-framework/`. Files outside it (e.g.
  `orchestration/prompts/dev.md`) cannot be wiki-linked — use relative markdown links.
- Use path-qualified wiki-links when names are ambiguous: `[[vault/README]]`, not
  `[[README]]`.
- `data-model.md` is the canonical target for `[[data-model]]`; do not create competing
  notes with that name.
- Do not invent wiki-links to notes that do not exist.

## 4. Skills

- `.agents/skills/` is the single shared skill root consumed by VS Code Copilot, Claude,
  and the harness `SkillsProvider`. New skills go there, following the agentskills.io
  spec: directory name = skill `name`, ≤64 chars, lowercase/hyphens; `description` ≤1024
  chars.
- Skills in the shared root: `aspire`, `create-new-task`, `dotnet-inspect`, `harness`
  (operate-the-harness umbrella), `obsidian`, `playwright-cli`, `review-dogfood`,
  `validation`. The `.claude/skills/` entries are pointers to these canonical copies.

## 5. Operational guardrails

- Local validation: `python -m pytest` (note: `/tests` is git-ignored; tests still run).
- The Python environment is the repo `.venv`; agent-framework packages mix stable and
  pre-release pins **by design** — read
  [the pin policy](local-delegation-framework/vault/package-pinning.md) before changing
  any `agent-framework-*` version.
- DevUI is a development-only surface: bind localhost, never expose it.
- Destructive operations (force-push, history rewrites, deletions outside task scope)
  require explicit human approval.
