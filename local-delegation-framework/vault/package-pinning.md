# Package Pinning Policy

This note records the dependency pinning rules for the `agent-framework-*` package family after the WS2-A upgrade (2026-06-10). Read this before "tidying" version pins in `requirements.txt`. Linked from the repo-root `AGENTS.md`.

## The stable + pre-release split is intentional

The Microsoft Agent Framework ships as a meta-package plus subpackages on **two different versioning tracks**:

- `agent-framework` / `agent-framework-core` (and a few others such as `agent-framework-foundry`, `agent-framework-openai`) follow **stable semver** — currently `1.8.1`.
- Provider/extra subpackages (`agent-framework-ollama`, `agent-framework-devui`, `agent-framework-a2a`, …) ship **date-versioned pre-releases** in the form `1.0.0bYYMMDD` — e.g. `1.0.0b260521`.

A requirements file that mixes `agent-framework==1.8.1` with `agent-framework-ollama==1.0.0b260521` is therefore **correct and expected**, not drift. Do not "normalize" the betas to `1.0.0`, and do not hold the core back to match the betas.

## Rules

1. Upgrade `agent-framework` (meta) and `agent-framework-core` together to the same stable version.
2. When the core moves, take the **latest available pre-release** of each actually-used extra (`ollama`, `devui`) at the same time; pip resolves the compatible set — record exactly what it resolved.
3. Pin everything exactly (`==`). The `_harness` namespace, skills, and the workflow functional API are `@experimental`; behaviour may change between date-builds.
4. After any upgrade, re-run the smoke checks: `python -m pytest tests`, import `agent_framework.ollama.OllamaChatClient`, and inspect `agent_framework.devui.serve`'s signature (it has already renamed `tracing_enabled` → `instrumentation_enabled` once).
5. Isolate experimental imports behind single modules (`orchestration/observability.py` pattern) so churn lands in one file.

## The `pip index versions` gotcha

`pip index versions agent-framework-ollama` reports **no matching distribution** unless pre-releases are considered. Always pass `--pre`:

```text
python -m pip index versions agent-framework-ollama --pre
```

The same applies to `pip install` when targeting a beta explicitly from a clean environment.

## Environment notes

- The interpreter is the repo `.venv`; on this machine a bare `python` can resolve to a different environment. Use the explicit path (`.venv/Scripts/python.exe`) for installs and verification.
- `agent-framework==1.8.1` pulls `agent-framework-core[all]`, which adds new transitive subpackages over time (e.g. `agent-framework-hyperlight` appeared with this upgrade). Refresh the full `agent-framework-*` block in `requirements.txt` from `pip list --format=freeze` after each upgrade.

## Upgrade history

| Date | Change |
| --- | --- |
| 2026-06-10 | `agent-framework` 1.0.0 → 1.8.1; `agent-framework-ollama` b260402 → b260521; `agent-framework-devui` b260402 → b260528 (WS2-A). `serve()` confirmed on `instrumentation_enabled`; DevUI signature shim removed. |
