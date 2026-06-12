"""``harness`` CLI (WS5) — subcommand front-end over the orchestration layer.

Subcommands: run, status, devui, eval, doctor.

Decision (WS5): argparse, not typer — it is already in use here and the CLI
surface is small; no new dependency is warranted.

Backwards compatibility: the Aspire AppHost invokes
``python -m orchestration --plan-id <id> [...]``.  ``main()`` detects that
legacy flag-first form and routes it to the ``run`` subcommand unchanged.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

from dotenv import load_dotenv

SUBCOMMANDS = ("run", "status", "devui", "eval", "doctor")


def _force_utf8_stdio() -> None:
    """Reconfigure stdout/stderr to UTF-8 so streamed model output (emoji,
    box-drawing, arrows) cannot raise UnicodeEncodeError on Windows, where
    piped streams default to the legacy ANSI codepage (cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: Sequence[str] | None = None) -> int:
    _force_utf8_stdio()
    args_in = list(sys.argv[1:] if argv is None else argv)
    # Legacy AppHost form: `python -m orchestration --plan-id X` → implicit run.
    if args_in and args_in[0].startswith("-") and args_in[0] not in ("-h", "--help"):
        args_in.insert(0, "run")

    parser = _build_parser()
    args = parser.parse_args(args_in)
    return int(args.func(args) or 0)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="harness",
        description="Hybrid Delegation Harness — plan/task orchestration CLI.",
    )
    sub = parser.add_subparsers(required=True)

    run_p = sub.add_parser("run", help="Execute the next pending task in a plan.")
    run_p.add_argument("--plan-id", required=True)
    run_p.add_argument("--no-stream", action="store_true")
    run_p.add_argument("--show-reasoning", action="store_true")
    run_p.add_argument("--heartbeat-seconds", type=float, default=15.0, metavar="N")
    run_p.add_argument("--task-id", help="Task awaiting review (with --verdict).")
    run_p.add_argument("--verdict", choices=["pass", "revise", "fail"])
    run_p.add_argument("--feedback", help="Feedback body for the .feedback.md artifact.")
    run_p.set_defaults(func=_cmd_run)

    status_p = sub.add_parser("status", help="Summarise plan/task state.")
    status_p.add_argument("--plan-id", help="One plan (default: all plans).")
    status_p.set_defaults(func=_cmd_status)

    devui_p = sub.add_parser("devui", help="Launch the DevUI for local agents.")
    devui_p.add_argument("--port", type=int, default=8080)
    devui_p.add_argument("--host", default="127.0.0.1")
    devui_p.add_argument("--no-open", action="store_true")
    devui_p.set_defaults(func=_cmd_devui)

    eval_p = sub.add_parser("eval", help="Evaluate a completed task's artifacts.")
    eval_p.add_argument("--plan-id", required=True)
    eval_p.add_argument("--task-id", required=True)
    eval_p.add_argument(
        "--no-judge", action="store_true", help="Deterministic checks only."
    )
    eval_p.set_defaults(func=_cmd_eval)

    doctor_p = sub.add_parser("doctor", help="Preflight the local environment.")
    doctor_p.set_defaults(func=_cmd_doctor)

    return parser


def _find_config() -> Path:
    """Locate config.yaml from cwd upwards so the CLI works repo-wide."""
    current = Path.cwd()
    for candidate in (current, *current.parents):
        config_path = candidate / "config.yaml"
        if config_path.is_file():
            return config_path
    # Fall back to the repository containing this package (editable install).
    return Path(__file__).resolve().parent.parent / "config.yaml"


def _load() -> dict[str, Any]:
    from orchestration.config import load_config

    load_dotenv()
    return load_config(_find_config())


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


def _cmd_run(args: argparse.Namespace) -> int:
    from orchestration.observability import configure_observability, flush_telemetry
    from orchestration.workflow import execute_plan_task, resume_plan_task

    if (args.verdict is None) != (args.task_id is None):
        print("error: --verdict and --task-id must be used together", file=sys.stderr)
        return 2
    if args.heartbeat_seconds <= 0:
        print("error: --heartbeat-seconds must be greater than zero", file=sys.stderr)
        return 2

    config = _load()
    configure_observability(default_service_name="orchestrator")
    try:
        if args.verdict:
            asyncio.run(
                resume_plan_task(
                    config,
                    plan_id=args.plan_id,
                    task_id=args.task_id,
                    verdict_value=args.verdict,
                    feedback_body=args.feedback,
                )
            )
        else:
            asyncio.run(
                execute_plan_task(
                    config,
                    plan_id=args.plan_id,
                    stream=not args.no_stream,
                    show_reasoning=args.show_reasoning,
                    heartbeat_seconds=args.heartbeat_seconds,
                )
            )
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        flush_telemetry()


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------


def _cmd_status(args: argparse.Namespace) -> int:
    from orchestration.config import get_orchestration_config

    config = _load()
    plans_dir = Path(get_orchestration_config(config)["plans_dir"])
    plan_dirs = (
        [plans_dir / args.plan_id]
        if args.plan_id
        else sorted(p for p in plans_dir.iterdir() if (p / "status.json").is_file())
    )

    exit_code = 0
    for plan_dir in plan_dirs:
        status_path = plan_dir / "status.json"
        if not status_path.is_file():
            print(f"{plan_dir.name}: no status.json")
            exit_code = 1
            continue
        data = json.loads(status_path.read_text(encoding="utf-8"))
        tasks: dict[str, str] = data.get("tasks", {})
        counts: dict[str, int] = {}
        for value in tasks.values():
            counts[value] = counts.get(value, 0) + 1
        summary = ", ".join(f"{count} {name}" for name, count in sorted(counts.items()))
        print(f"{data.get('plan_id', plan_dir.name)}: {summary or 'no tasks'}")
        for task_id, value in sorted(tasks.items()):
            print(f"  {task_id}: {value}")
    return exit_code


# ---------------------------------------------------------------------------
# devui
# ---------------------------------------------------------------------------


def _cmd_devui(args: argparse.Namespace) -> int:
    from orchestration import devui_app

    forwarded = ["--port", str(args.port), "--host", args.host]
    if args.no_open:
        forwarded.append("--no-open")
    sys.argv = [sys.argv[0], *forwarded]
    devui_app.main()
    return 0


# ---------------------------------------------------------------------------
# eval
# ---------------------------------------------------------------------------


def _cmd_eval(args: argparse.Namespace) -> int:
    from orchestration.evals import evaluate_task
    from orchestration.observability import configure_observability, flush_telemetry

    config = _load()
    # Judge calls are agent calls — trace them like everything else (WS1).
    configure_observability(default_service_name="harness-eval")
    try:
        summary = asyncio.run(
            evaluate_task(
                config, args.plan_id, args.task_id, skip_judge=args.no_judge
            )
        )
    finally:
        flush_telemetry()
    deterministic_ok = bool(summary["deterministic_passed"])
    judge_verdict = summary["judge"].get("verdict")
    print(
        f"[eval] deterministic: {'pass' if deterministic_ok else 'FAIL'}; "
        f"judge: {judge_verdict}"
    )
    return 0 if deterministic_ok and judge_verdict != "fail" else 1


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------


def _cmd_doctor(_args: argparse.Namespace) -> int:
    """Actionable preflight: config, packages, Ollama, Obsidian, OTLP."""
    results: list[tuple[str, str, str]] = []  # (check, PASS/WARN/FAIL, detail)

    # Config validity (also validates toolset references and prompt paths).
    config: dict[str, Any] | None = None
    try:
        config = _load()
        from orchestration.config import get_agent_config
        from orchestration.toolsets import resolve_agent_tools

        for role in (config.get("agents") or {}):
            agent_config = get_agent_config(config, role)
            prompt = agent_config.get("system_prompt_path")
            if prompt and not Path(str(prompt)).is_file():
                raise FileNotFoundError(f"agents.{role} prompt missing: {prompt}")
            resolve_agent_tools(config, agent_config, include_mcp=False)
        results.append(("config.yaml", "PASS", "agents, prompts, and toolsets resolve"))
    except Exception as exc:  # noqa: BLE001
        results.append(("config.yaml", "FAIL", str(exc)))

    # Package pins.
    try:
        from importlib.metadata import version

        af = version("agent-framework")
        ollama_pkg = version("agent-framework-ollama")
        results.append(
            ("packages", "PASS", f"agent-framework {af}, ollama extra {ollama_pkg}")
        )
    except Exception as exc:  # noqa: BLE001
        results.append(("packages", "FAIL", f"agent-framework not importable: {exc}"))

    # Ollama reachability.
    ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    results.append(_probe_http("ollama", f"{ollama_host.rstrip('/')}/api/tags"))

    # Obsidian CLI (needed by the obsidian skill, not the orchestrator).
    try:
        proc = subprocess.run(  # noqa: S603,S607
            ["obsidian", "version"], capture_output=True, text=True, timeout=15
        )
        if proc.returncode == 0:
            results.append(("obsidian", "PASS", (proc.stdout or "").strip()[:80]))
        else:
            results.append(
                ("obsidian", "WARN", "CLI present but the Obsidian app is not running")
            )
    except FileNotFoundError:
        results.append(("obsidian", "WARN", "CLI not on PATH (skill unavailable)"))
    except Exception as exc:  # noqa: BLE001
        results.append(("obsidian", "WARN", str(exc)))

    # OTLP endpoint.
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
    if not endpoint:
        results.append(
            ("otlp", "WARN", "OTEL_EXPORTER_OTLP_ENDPOINT unset (no traces exported)")
        )
    else:
        results.append(_probe_tcp("otlp", endpoint))

    width = max(len(name) for name, _, _ in results)
    failed = False
    for name, state, detail in results:
        failed = failed or state == "FAIL"
        print(f"{name.ljust(width)}  {state:4}  {detail}")
    return 1 if failed else 0


def _probe_http(name: str, url: str) -> tuple[str, str, str]:
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(url, timeout=3) as response:  # noqa: S310
            return (name, "PASS", f"{url} -> HTTP {response.status}")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return (name, "WARN", f"{url} unreachable ({exc})")


def _probe_tcp(name: str, endpoint: str) -> tuple[str, str, str]:
    from urllib.parse import urlparse

    parsed = urlparse(endpoint if "//" in endpoint else f"//{endpoint}")
    host = parsed.hostname or "localhost"
    port = parsed.port or 4317
    try:
        with socket.create_connection((host, port), timeout=3):
            return (name, "PASS", f"{host}:{port} accepts connections")
    except OSError as exc:
        return (name, "WARN", f"{host}:{port} unreachable ({exc})")


if __name__ == "__main__":
    raise SystemExit(main())
