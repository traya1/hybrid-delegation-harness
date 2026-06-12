"""Task dispatch and dependency resolution."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from orchestration.agent_registry import build_agent
from orchestration.config import get_agent_config, get_orchestration_config
from orchestration.context_resolver import ResolutionError, resolve_task_context
from orchestration.models import PlanStatus, Task, TaskStatus
from orchestration.task_io import (
    _find_task_file,
    load_status,
    load_task,
    next_pending,
    reconcile_plan_status,
    save_status,
    save_task,
)

logger = logging.getLogger(__name__)

_RECOVERY_HINT = (
    "Fix the failure, inspect task artifacts and any working-tree changes, "
    "then reset the task to pending in both frontmatter and status.json only "
    "if safe to retry."
)


async def run(
    config: Mapping[str, Any],
    plan_id: str,
    *,
    stream: bool = False,
    show_reasoning: bool = False,
    heartbeat_seconds: float = 15.0,
) -> None:
    """Execute the next pending task in the named plan.

    One task per invocation.  The execution path is:
    1. Load status.json and locate the plan directory.
    2. Pick the first eligible pending task (dependencies satisfied).
    3. Enforce the validation-first dispatch gate (validated_refs +
       .validation.md evidence) and the agent preflight.
    4. Transition task to ``in_progress``; persist both status surfaces.
    5. Resolve wiki-links in the task body.
    6. Dispatch to the configured Ollama agent.
    7. Write resolved context and agent output as sibling artifacts.
    8. Transition task to ``review``; persist both status surfaces.

    If setup or execution fails after the task is selected, a ``.failure.md``
    sibling artifact is written and the task is moved to ``blocked`` so a
    later run does not silently skip an interrupted attempt.
    """
    orchestration_config = get_orchestration_config(config)
    plans_dir = Path(orchestration_config["plans_dir"])
    vault_path = Path(orchestration_config["vault_path"])
    token_budget: int = int(orchestration_config.get("default_token_budget", 4000))

    plan_dir = plans_dir / plan_id
    if not plan_dir.is_dir():
        raise FileNotFoundError(f"Plan directory not found: {plan_dir}")

    status = load_status(plan_dir)
    tasks_dir = plan_dir / "tasks"

    # Self-heal any drift between task frontmatter and status.json before
    # picking the next task.  Without this, a crash between save_task() and
    # save_status() (or vice versa) would leave the plan permanently stuck.
    status = reconcile_plan_status(plan_dir, status)

    task = next_pending(plan_dir, status)
    if task is None:
        _print_no_pending_diagnostics(plan_id, plan_dir, status)
        return

    print(f"[orchestrator] Picked task {task.id}: {task.title}")

    # --- Locate task file ---------------------------------------------------
    task_file = _find_task_file(tasks_dir, task.id)
    if task_file is None:
        raise FileNotFoundError(
            f"No task file found for task_id '{task.id}' in {tasks_dir}"
        )

    # --- Validation-first dispatch gate (WS0) -------------------------------
    # Presence + shape check only; semantic quality is reviewed by humans.
    try:
        _validate_task_evidence(task, task_file)
    except Exception as exc:
        failure_path = _block_task_with_failure(
            task,
            status,
            task_file,
            stage="validation_gate",
            exc=exc,
        )
        _print_failure_summary(task.id, "validation_gate", exc, failure_path)
        return

    # --- Preflight agent configuration before claiming the task ------------
    agent_role = task.agent
    try:
        agent_config = _validate_agent_setup(config, agent_role)
    except Exception as exc:
        failure_path = _block_task_with_failure(
            task,
            status,
            task_file,
            stage="agent_preflight",
            exc=exc,
        )
        _print_failure_summary(task.id, "agent_preflight", exc, failure_path)
        return

    # --- Transition: pending -> in_progress ---------------------------------
    # Write order: task frontmatter first, then status.json.  If the second
    # write fails, the worst-case drift is "frontmatter ahead" which the
    # reconcile pass at the next run() invocation can self-heal.
    task.status = TaskStatus.IN_PROGRESS
    status.tasks[task.id] = TaskStatus.IN_PROGRESS
    save_task(task, task_file)
    save_status(plan_dir, status)
    print(f"[orchestrator] Task {task.id} -> in_progress")

    # --- Execute claimed task -----------------------------------------------
    stage = "context_resolution"
    try:
        resolved_context, report = resolve_task_context(
            task_file, vault_path, token_budget
        )

        stage = "resolved_context_write"
        stem = task_file.stem
        resolved_path = tasks_dir / f"{stem}.resolved.md"
        resolved_path.write_text(resolved_context, encoding="utf-8")
        print(f"[orchestrator] Resolved context written to {resolved_path.name}")
        if report.truncation_applied:
            print(
                f"  [warn] Budget truncation applied; "
                f"dropped: {report.omitted_links}"
            )

        stage = "agent_setup"
        # Shared helper handles factory lookup + config resolution
        agent = await build_agent(config, agent_role)
        temperature = float(agent_config.get("temperature", 0.3))
        run_options: dict[str, Any] = {"temperature": temperature}
        if show_reasoning:
            run_options["think"] = True

        print(
            f"[orchestrator] Dispatching to '{agent_role}' agent "
            f"(model: {agent_config['model']})"
        )

        stage = "agent_invocation"
        output_text, trace_content = await _invoke_agent(
            agent,
            resolved_context,
            run_options,
            agent_role=agent_role,
            stream=stream,
            show_reasoning=show_reasoning,
            heartbeat_seconds=heartbeat_seconds,
        )

        stage = "output_write"
        output_path = tasks_dir / f"{stem}.output.md"
        output_path.write_text(output_text, encoding="utf-8")
        print(f"[orchestrator] Agent output written to {output_path.name}")

        stage = "trace_write"
        trace_path = tasks_dir / f"{stem}.trace.md"
        trace_path.write_text(trace_content, encoding="utf-8")
        print(f"[orchestrator] Trace written to {trace_path.name}")

        stage = "review_transition"
        task.status = TaskStatus.REVIEW
        status.tasks[task.id] = TaskStatus.REVIEW
        save_task(task, task_file)
        save_status(plan_dir, status)
        print(f"[orchestrator] Task {task.id} -> review")
    except ResolutionError as exc:
        logger.error("Context resolution failed for task %s: %s", task.id, exc)
        failure_path = _block_task_with_failure(
            task,
            status,
            task_file,
            stage="context_resolution",
            exc=exc,
        )
        _print_failure_summary(task.id, "context_resolution", exc, failure_path)
    except (KeyboardInterrupt, asyncio.CancelledError) as exc:
        failure_path = _block_task_with_failure(
            task,
            status,
            task_file,
            stage="interrupted",
            exc=exc,
        )
        _print_failure_summary(task.id, "interrupted", exc, failure_path)
        raise
    except Exception as exc:
        failure_path = _block_task_with_failure(
            task,
            status,
            task_file,
            stage=stage,
            exc=exc,
        )
        _print_failure_summary(task.id, stage, exc, failure_path)


def _validate_task_evidence(task: Task, task_file: Path) -> Path:
    """Enforce the validation-first dispatch gate (presence + shape only).

    Dispatch requires both evidence surfaces defined by the validation skill
    (.agents/skills/validation/SKILL.md):

    1. frontmatter ``validated_refs`` — a non-empty list of non-empty strings
    2. a non-empty sibling ``<task-stem>.validation.md`` artifact

    Returns the evidence artifact path on success.  Raises ``ValueError``
    listing every problem found.  The gate deliberately does not judge the
    semantic quality of the evidence — that is the reviewer's job — so
    unattended runs never stall on subjective checks.
    """
    problems: list[str] = []

    refs = task.validated_refs
    if refs is None or refs == []:
        problems.append("frontmatter 'validated_refs' is missing or empty")
    elif not isinstance(refs, list):
        problems.append(
            "frontmatter 'validated_refs' must be a list of citation strings, "
            f"got {type(refs).__name__}"
        )
    elif not all(isinstance(item, str) and item.strip() for item in refs):
        problems.append(
            "frontmatter 'validated_refs' entries must all be non-empty strings"
        )

    evidence_path = task_file.with_name(f"{task_file.stem}.validation.md")
    if not evidence_path.is_file():
        problems.append(
            f"validation evidence artifact missing: {evidence_path.name}"
        )
    elif not evidence_path.read_text(encoding="utf-8").strip():
        problems.append(
            f"validation evidence artifact is empty: {evidence_path.name}"
        )

    if problems:
        details = "\n".join(f"- {problem}" for problem in problems)
        raise ValueError(
            f"Task {task.id} failed the validation-first dispatch gate:\n"
            f"{details}\n"
            "Record evidence per the validation skill "
            "(.agents/skills/validation/SKILL.md): cite sources with access "
            "dates in 'validated_refs' and write the sibling .validation.md "
            "artifact, then reset the task to pending."
        )
    return evidence_path


def _validate_agent_setup(
    config: Mapping[str, Any],
    agent_role: str,
) -> dict[str, Any]:
    """Return agent config after checking local setup errors we can diagnose."""
    from orchestration.agent_registry import agent_factories
    
    factories = agent_factories()
    if agent_role not in factories:
        raise ValueError(f"Unknown agent role '{agent_role}'")

    agent_config = get_agent_config(config, agent_role)
    prompt_path = agent_config.get("system_prompt_path")
    if prompt_path is None:
        return agent_config

    resolved_prompt_path = Path(str(prompt_path))
    if not resolved_prompt_path.is_file():
        raise FileNotFoundError(
            f"[{agent_role}] Prompt file not found: {resolved_prompt_path}\n"
            f"Check the agents.{agent_role}.system_prompt_path value in config.yaml."
        )
    try:
        resolved_prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise OSError(
            f"[{agent_role}] Prompt file is not readable: {resolved_prompt_path}"
        ) from exc

    return agent_config


def _block_task_with_failure(
    task: Task,
    status: PlanStatus,
    task_file: Path,
    *,
    stage: str,
    exc: BaseException,
) -> Path:
    """Persist a failure artifact and mark the task blocked on both surfaces."""
    failure_path = _write_failure_artifact(
        task_file,
        task_id=task.id,
        stage=stage,
        exc=exc,
    )
    task.status = TaskStatus.BLOCKED
    status.tasks[task.id] = TaskStatus.BLOCKED
    save_task(task, task_file)
    save_status(task_file.parent.parent, status)
    return failure_path


def _write_failure_artifact(
    task_file: Path,
    *,
    task_id: str,
    stage: str,
    exc: BaseException,
) -> Path:
    """Write a durable sibling artifact describing a failed execution attempt."""
    failure_path = task_file.with_name(f"{task_file.stem}.failure.md")
    message = str(exc).strip() or "(no message)"
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    content = (
        "# Task Failure\n\n"
        f"**Task:** {task_id}\n"
        f"**Stage:** {stage}\n"
        f"**Recorded:** {recorded_at}\n\n"
        "## Error\n\n"
        f"- Type: `{type(exc).__name__}`\n"
        "- Message:\n\n"
        "```text\n"
        f"{message}\n"
        "```\n\n"
        "## Recovery\n\n"
        f"{_RECOVERY_HINT}\n"
    )
    failure_path.write_text(content, encoding="utf-8")
    return failure_path


def _print_failure_summary(
    task_id: str,
    stage: str,
    exc: BaseException,
    failure_path: Path,
) -> None:
    """Print the concise operator-facing summary for a blocked task."""
    print(f"[orchestrator] Task {task_id} -> blocked ({stage} failure)")
    print(f"  {type(exc).__name__}: {exc}")
    print(f"  Failure details written to {failure_path.name}")
    print(f"  {_RECOVERY_HINT}")


def _print_no_pending_diagnostics(
    plan_id: str,
    plan_dir: Path,
    status: PlanStatus,
) -> None:
    """Print no-pending status plus the reasons work is stalled.

    Beyond outright failures, the common case is a pending task whose
    dependency has not reached ``done`` (e.g. it is still in review):
    ``next_pending`` correctly withholds it, which can look like an empty
    plan. Spell out the blocking chain so the operator knows what to act on.
    """
    print(f"No pending tasks in plan '{plan_id}'.")

    tasks_dir = plan_dir / "tasks"
    done_ids = {
        task_id
        for task_id, task_status in status.tasks.items()
        if task_status == TaskStatus.DONE
    }

    # Pending tasks withheld because a dependency has not reached ``done``.
    gated: list[tuple[str, list[str]]] = []
    for task_id in sorted(
        tid for tid, st in status.tasks.items() if st == TaskStatus.PENDING
    ):
        path = _find_task_file(tasks_dir, task_id)
        if path is None:
            continue
        task = load_task(path, status_override=TaskStatus.PENDING)
        unmet = [dep for dep in task.depends_on if dep not in done_ids]
        if unmet:
            gated.append((task_id, unmet))

    if gated:
        print("[orchestrator] Pending tasks waiting on unfinished dependencies:")
        for task_id, unmet in gated:
            deps = ", ".join(
                f"{dep} ({status.tasks[dep].value})"
                if dep in status.tasks
                else f"{dep} (not in status.json)"
                for dep in unmet
            )
            print(f"  - {task_id}: blocked by {deps}")
        print(
            "  Advance the blocking dependency (e.g. complete its review) to "
            "release these tasks."
        )

    # Tasks parked in a state that needs a human: failures, in-flight crashes,
    # or a review awaiting a verdict.
    attention_statuses = {
        TaskStatus.BLOCKED,
        TaskStatus.IN_PROGRESS,
        TaskStatus.REVIEW,
    }
    attention_tasks = [
        (task_id, task_status)
        for task_id, task_status in sorted(status.tasks.items())
        if task_status in attention_statuses
    ]
    if not attention_tasks:
        return

    print("[orchestrator] Tasks needing attention:")
    for task_id, task_status in attention_tasks:
        task_file = _find_task_file(tasks_dir, task_id)
        task_name = task_file.name if task_file is not None else "task file missing"
        print(f"  - {task_id}: {task_status.value} ({task_name})")
        if task_file is not None:
            failure_path = task_file.with_name(f"{task_file.stem}.failure.md")
            if failure_path.exists():
                print(f"    failure: {failure_path.name}")

    # The recovery hint is about retrying failed/crashed work; it does not
    # apply to a task that is merely awaiting a review verdict.
    if any(st in (TaskStatus.BLOCKED, TaskStatus.IN_PROGRESS) for _, st in attention_tasks):
        print(f"  {_RECOVERY_HINT}")
    if any(st == TaskStatus.REVIEW for _, st in attention_tasks):
        print(
            "  Tasks in review need a verdict to advance: "
            "harness run --plan-id <plan> --task-id <id> --verdict pass|revise|fail"
        )


async def _invoke_agent(
    agent: Any,
    prompt: str,
    options: dict[str, Any],
    *,
    agent_role: str,
    stream: bool,
    show_reasoning: bool,
    heartbeat_seconds: float,
) -> tuple[str, str]:
    """Invoke the agent and return ``(output_text, trace_content)``."""
    if stream:
        try:
            stream_result = agent.run(prompt, stream=True, options=options)
        except TypeError:
            stream_result = None
        if stream_result is not None and hasattr(stream_result, "__aiter__"):
            return await _invoke_streaming(
                stream_result,
                agent_role=agent_role,
                show_reasoning=show_reasoning,
            )
        # stream_result is a coroutine (unsupported SDK) or None — close it and fall back.
        if hasattr(stream_result, "close"):
            stream_result.close()
        logger.warning("Streaming unavailable; falling back to blocking run.")
        print(f"[agent:{agent_role}] streaming unavailable; using blocking mode.", flush=True)
    return await _invoke_blocking(
        agent, prompt, options, agent_role=agent_role, heartbeat_seconds=heartbeat_seconds
    )


def _print_reasoning_block(agent_role: str, reasoning_chunks: list[str]) -> None:
    """Print buffered reasoning as a single readable terminal section."""
    bar = "\u2500" * 60
    print(f"\n[agent:{agent_role}] \u2500\u2500 reasoning {bar}", flush=True)
    print("".join(reasoning_chunks), flush=True)
    print(f"[agent:{agent_role}] \u2500\u2500 end reasoning {bar}\n", flush=True)


async def _invoke_streaming(
    stream_result: Any,
    *,
    agent_role: str,
    show_reasoning: bool,
) -> tuple[str, str]:
    """Consume a ResponseStream, printing chunks live, and return ``(output_text, trace_content)``."""
    chunks: list[str] = []
    reasoning_chunks: list[str] = []
    _response_started = False

    async for update in stream_result:
        if show_reasoning:
            for content in getattr(update, "contents", []):
                if getattr(content, "type", None) == "text_reasoning":
                    text = getattr(content, "text", None) or ""
                    if text:
                        reasoning_chunks.append(text)
        chunk = getattr(update, "text", None) or ""
        if chunk:
            if not _response_started:
                if show_reasoning and reasoning_chunks:
                    _print_reasoning_block(agent_role, reasoning_chunks)
                print(f"[agent:{agent_role}] ", end="", flush=True)
                _response_started = True
            print(chunk, end="", flush=True)
            chunks.append(chunk)

    if show_reasoning and reasoning_chunks and not _response_started:
        # Reasoning emitted but no response chunks arrived.
        _print_reasoning_block(agent_role, reasoning_chunks)
    if _response_started:
        print()  # trailing newline after response

    if show_reasoning and not reasoning_chunks:
        print(f"[agent:{agent_role}] (no reasoning content emitted)", flush=True)

    final = await stream_result.get_final_response()
    output_text: str = final.text if hasattr(final, "text") else str(final)

    trace_content = _build_trace(
        agent_role=agent_role,
        chunks=chunks,
        reasoning_chunks=reasoning_chunks,
    )
    return output_text, trace_content


async def _invoke_blocking(
    agent: Any,
    prompt: str,
    options: dict[str, Any],
    *,
    agent_role: str,
    heartbeat_seconds: float,
) -> tuple[str, str]:
    """Run the agent in blocking mode with a periodic heartbeat printed to stdout."""
    start = time.monotonic()
    heartbeat_msgs: list[str] = []

    async def _heartbeat() -> None:
        while True:
            await asyncio.sleep(heartbeat_seconds)
            elapsed = int(time.monotonic() - start)
            msg = f"[agent:{agent_role}] still running after {elapsed}s..."
            print(msg, flush=True)
            heartbeat_msgs.append(msg)

    heartbeat_task = asyncio.create_task(_heartbeat())
    try:
        try:
            result = await agent.run(prompt, options=options)
        except TypeError:
            logger.warning("Agent.run() does not accept 'options' keyword; retrying without it.")
            result = await agent.run(prompt)
        output_text: str = result.text if hasattr(result, "text") else str(result)
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass

    trace_content = _build_trace(agent_role=agent_role, heartbeat_msgs=heartbeat_msgs)
    return output_text, trace_content


def _build_trace(
    *,
    agent_role: str,
    chunks: list[str] | None = None,
    reasoning_chunks: list[str] | None = None,
    heartbeat_msgs: list[str] | None = None,
) -> str:
    """Build the content for a .trace.md artifact."""
    parts: list[str] = [f"# Run Trace\n\n**Agent:** {agent_role}\n"]
    if chunks:
        parts.append("\n## Response\n\n")
        parts.append("".join(chunks))
        parts.append("\n")
    if reasoning_chunks:
        parts.append("\n## Reasoning\n\n")
        parts.append("".join(reasoning_chunks))
        parts.append("\n")
    if heartbeat_msgs:
        parts.append("\n## Heartbeat\n\n")
        parts.extend(f"- {m}\n" for m in heartbeat_msgs)
    return "".join(parts)
