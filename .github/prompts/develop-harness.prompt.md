---
agent: Plan
description: Enter a scoped session to develop the harness (orchestration, tests, vault). Excludes generated plan artifacts.
---

# Develop the harness — scope locked to source

You are working on the **harness itself**, not on dogfooded output.

## In scope
- `orchestration/**`
- `tests/**`
- `local-delegation-framework/vault/**` (ADRs about the orchestrator, data-model,
  api-contract, dev-worker-guidelines)
- `PRD.md`
- `config.yaml` when relevant to wiring

## Hard boundary — do NOT read or modify
- `local-delegation-framework/plans/**`
  These are generated dogfood artifacts, not source. Reading real plan output to
  understand the harness will cross-wire the two scopes.

## How to work
1. Ground changes in the vault knowledge base:
   `local-delegation-framework/vault/data-model.md`,
   `local-delegation-framework/vault/api-contract.md`,
   `local-delegation-framework/vault/dev-worker-guidelines.md`, and the relevant ADR.
2. If you need example task/output/feedback shapes, use the schemas in
   `local-delegation-framework/vault/data-model.md` and
   `local-delegation-framework/vault/api-contract.md` — NOT real files under
   `local-delegation-framework/plans/`.
3. Follow existing conventions in `orchestration/` and keep changes minimal and
   scoped to the request.

If a request would require inspecting actual dogfooded output under
`local-delegation-framework/plans/`, STOP and tell me you'd be crossing the
scope boundary, and ask me to switch to the review mode instead.