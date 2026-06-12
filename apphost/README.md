# Aspire AppHost

Runs the harness as a managed, observable distributed app: the Python orchestrator becomes an Aspire resource with OTLP tracing wired to the dashboard, and Ollama is either referenced natively or fully managed as a container.

This is optional — `harness run` works standalone (see the [root README](../README.md)). Use the AppHost when you want the Aspire dashboard: live traces of agent calls, tool calls, and workflow stages, plus console logs and resource lifecycle in one place.

## Prerequisites

- [.NET 10 SDK](https://dotnet.microsoft.com/download)
- [Aspire](https://learn.microsoft.com/dotnet/aspire/) 13.4+ (`dotnet workload` or the `aspire` CLI; `aspire.config.json` here already points the CLI at this project)
- A Python virtual environment at the **repo root** (`.venv`) with the harness installed — the AppHost launches `python -m orchestration` from the repo root, so complete the root README's Quick Start first
- Ollama, in one of the two modes below

## Configuration

Set these before first run (in `appsettings.json`, [user secrets](https://learn.microsoft.com/aspnet/core/security/app-secrets), or environment variables):

| Setting | Env var | Default | Notes |
|---|---|---|---|
| `Orchestrator:PlanId` | `ORCHESTRATOR__PLANID` | `harness-improvements` | **Set this to your plan id.** The default is a historical internal plan name that does not exist in this repo — the orchestrator will exit immediately if the plan directory is missing. |
| `Ollama:UseContainer` | `Ollama__UseContainer` | `false` | See Ollama modes below. |
| `Ollama:NativeEndpoint` | `Ollama__NativeEndpoint` | `http://localhost:11434` | Only used when `UseContainer` is `false`. |

The AppHost reads `agents.<role>.model` from the repo-root [config.yaml](../config.yaml) at startup — it is the single source of truth for agent models, and a malformed config fails fast.

## Ollama modes

**Native (default).** You run Ollama yourself on the host (any GPU vendor works, including AMD). Pull the models named in `config.yaml` manually (`ollama pull <model>`); the AppHost points the orchestrator at `Ollama:NativeEndpoint`.

**Container (`Ollama:UseContainer=true`).** Aspire manages an Ollama container with a persistent model volume and Open WebUI, pinned to host port 11434, and pulls every model declared in `config.yaml` automatically — no manual `ollama pull`. Requires Docker (or Podman) **with NVIDIA GPU passthrough**; container GPU acceleration is NVIDIA-only, which is why native mode is the default.

## Run

```console
cd apphost
dotnet run        # or: aspire run
```

The dashboard URL (with a login token) is printed to the console. From there:

- **Resources** — the `orchestrator` resource (and, in container mode, `ollama`, its models, and Open WebUI)
- **Traces** — every agent call, tool call, and workflow stage of the run
- **Console** — the orchestrator's streamed output

The orchestrator runs one task to the review gate and exits; that is normal. Apply the verdict from a terminal (`harness run --plan-id <id> --task-id <NNN> --verdict ...`) and restart the AppHost run for the next task.
