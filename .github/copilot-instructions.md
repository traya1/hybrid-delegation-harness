# Copilot instructions — local delegation framework

This repo is BOTH a harness under development AND a place where the harness is
dogfooded. There are two Obsidian vaults with deliberately separate scopes:

- `local-delegation-framework/vault/` — the harness's own knowledge base
  (ADRs about the orchestrator, data-model, api-contract, dev guidelines).
- `local-delegation-framework/plans/<plan-id>/` — dogfooded execution artifacts
  (plan.md, tasks/*.md, *.output.md, *.trace.md, plan-local ADR/ + general-docs/).

## Two work modes — never mix them in one session
1. REVIEW DOGFOODED OUTPUT: scope is a single
   `local-delegation-framework/plans/<plan-id>/` directory.
   Treat that directory as an opaque downstream project. Evaluate `.output.md`
   ONLY against that task's spec + its plan-local `ADR/` and `general-docs/`.
   Do NOT read or reason about `orchestration/`, `tests/`,
   `local-delegation-framework/vault/`, `PRD.md`, or `config.yaml`.
2. DEVELOP THE HARNESS: scope is `orchestration/`, `tests/`,
   `local-delegation-framework/vault/`, `PRD.md`, and `config.yaml`.
   Do NOT read or modify anything under `local-delegation-framework/plans/`;
   those are generated artifacts, not source.

If the active request does not make the mode obvious, ASK which mode before
reading files. Do not cross the boundary "to be helpful."