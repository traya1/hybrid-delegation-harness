# Hybrid Delegation Harness

A file-based cloud/local agent workflow for using frontier models where reasoning matters and local models where volume matters: a frontier model (GitHub Copilot / Claude Code) plans and reviews, local Ollama agents execute, and markdown files in an Obsidian vault are the integration layer between them.

The runtime is built on the [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) (MAF): the run loop is a MAF Workflow with a checkpointed review gate, agents are MAF chat agents over Ollama, and every run is traced with OpenTelemetry for inspection in the Aspire dashboard. The file-based contracts (`plan.md`, `tasks/*.md`, `status.json`) are canonical - the workflow engine and its checkpoints are recovery state, never the source of truth.

## What Is Included

- `orchestration/` - the Python orchestrator package, installable as the `harness` CLI (`run`, `status`, `devui`, `eval`, `doctor`)
- `local-delegation-framework/vault/` - the Obsidian knowledge base: usage guide, file contracts (`api-contract.md`, `data-model.md`), ADRs, and the package-pinning policy
- `local-delegation-framework/plans/` - empty plan surface with documentation and a placeholder plan
- `apphost/` - a .NET Aspire AppHost that runs Ollama and the orchestrator as managed, observable resources (see [apphost/README.md](apphost/README.md))
- `.agents/skills/` - shared agent skills ([agentskills.io](https://agentskills.io) layout) for task authoring, validation evidence, harness operation, output review, and supporting tools
- `config.yaml`, `requirements.txt`, `pyproject.toml` - runtime configuration and dependencies

## What Is Intentionally Excluded

- In-progress plan directories (the dogfood plans used to build the harness itself)
- Work-in-progress vault roadmap documents
- `tests/` and local sample apps
- Obsidian workspace state under `.obsidian/`

> [!NOTE]
> The vault documentation is accurate to the file contracts but lags some of the newest runtime features in places; a documentation refresh pass is planned.

## Prerequisites

- Python 3.13 (3.11+ supported)
- [Ollama](https://ollama.com) running locally with the models named in [config.yaml](config.yaml) pulled (defaults: `qwen3.6:latest`, `qwen3.5:27b` - substitute your own and update the config)
- Obsidian, if you want wiki-link authoring and graph navigation (optional)
- .NET 10 SDK + Aspire, only if you want the managed AppHost runtime and dashboard (optional - see [apphost/README.md](apphost/README.md))

## Quick Start

1. Create and activate a virtual environment at the repo root (`python -m venv .venv`).
2. Install the pinned dependencies, then the package itself:

   ```console
   python -m pip install --pre -r requirements.txt
   python -m pip install -e .
   ```

3. Update [config.yaml](config.yaml) with your local Ollama model names.
4. Run `harness doctor` - it preflights config, packages, Ollama reachability, the optional Obsidian CLI, and the optional OTLP endpoint, and tells you what to fix.
5. Open `local-delegation-framework/` as an Obsidian vault (optional but recommended).
6. Create a plan under `local-delegation-framework/plans/<plan-id>/` following [local-delegation-framework/plans/README.md](local-delegation-framework/plans/README.md), and author tasks with the `create-new-task` skill - every task needs validation evidence (a `.validation.md` sibling) before the orchestrator will dispatch it.
7. Execute the next pending task:

   ```console
   harness run --plan-id <plan-id>
   ```

8. The run pauses at the review gate with the task in `review` status. Inspect the `.output.md` artifact (the `review-dogfood` skill structures this), then apply a verdict:

   ```console
   harness run --plan-id <plan-id> --task-id <NNN> --verdict pass|revise|fail --feedback "..."
   ```

9. Optionally score the result - deterministic checks plus an LLM judge (any OpenAI-compatible endpoint; local Ollama by default):

   ```console
   harness eval --plan-id <plan-id> --task-id <NNN>
   ```

`harness status` summarises every plan's task states. `harness devui` launches the MAF DevUI on `127.0.0.1:8080` to chat with the configured agents directly. `python -m orchestration --plan-id <id>` remains equivalent to `harness run` (it is the contract the AppHost uses).

## Observability

Every run emits OpenTelemetry traces (agent calls, tool calls, workflow stages). The easiest way to see them is the Aspire dashboard via the AppHost ([apphost/README.md](apphost/README.md)); alternatively set `OTEL_EXPORTER_OTLP_ENDPOINT` to any OTLP collector before `harness run`.

## Docs

- [local-delegation-framework/vault/README.md](local-delegation-framework/vault/README.md) - how the knowledge base, plans, artifacts, and review loop fit together (start here)
- [local-delegation-framework/vault/api-contract.md](local-delegation-framework/vault/api-contract.md) - the file-based integration contract
- [local-delegation-framework/vault/data-model.md](local-delegation-framework/vault/data-model.md) - task/feedback/status schemas and artifacts
- [PRD.md](PRD.md) - product requirements and design rationale
- [AGENTS.md](AGENTS.md) - operating instructions for coding agents working in this repo
