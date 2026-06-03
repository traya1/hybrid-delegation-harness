# Local Delegation Harness

This directory is a staged export candidate for the shareable harness. It keeps the runtime, vault knowledge base, and assistant workflow assets while excluding in-progress dogfood plan contents, private tests, Aspire wiring, and sidecar integrations.

## What Is Included

- Python orchestrator runtime under `orchestration/`
- Obsidian knowledge base under `local-delegation-framework/vault/`
- Empty `local-delegation-framework/plans/` surface with documentation only
- Copilot and Claude workflow prompts/instructions for harness development and plan review
- Minimal runtime configuration and dependency set

## What Is Intentionally Excluded

- Existing or in-progress plan directories under `local-delegation-framework/plans/`
- `tests/`
- `apphost/` and `local-delegation-framework.sln`
- `WorkItem-CLI/`
- Obsidian workspace state under `.obsidian/`

## Prerequisites

- Python 3.13
- Ollama running locally
- One or more local Ollama models chosen by your team
- Obsidian, if you want wiki-link authoring and graph navigation

## Quick Start

1. Create and activate a virtual environment.
1. Install dependencies with `python -m pip install --pre -r requirements.txt`.
1. Update [config.yaml](config.yaml) with your chosen local Ollama model names.
1. Use Obsidian and open `local-delegation-framework/` as the vault root.
1. Create a new plan under `local-delegation-framework/plans/<plan-id>/` using [local-delegation-framework/plans/README.md](local-delegation-framework/plans/README.md).
1. Use Plan mode in your preferred expereince to plan the contents of the first task.
1. Use /create-new-task skill to convert the plan into a formatted `XXX-task.md` file.
1. Run `python -m orchestration --plan-id <plan-id-folder>` from the repo root.

> [!NOTE]
> Plan.md just a PRD. This will be updated in a future update to reduce confusion.

Post execution, the `/review-dogfood` skill can be used to start a review of the output.

> [!IMPORTANT]
> Current output files are in markdown where code is placed within fenced code blocks.

## Docs

- [local-delegation-framework/vault/README.md](local-delegation-framework/vault/README.md) explains how the reusable Obsidian knowledge base fits the harness.
