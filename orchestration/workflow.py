"""MAF functional-workflow run loop (WS2-C rebuild).

This module is the single place that touches the experimental
``FUNCTIONAL_WORKFLOWS`` surface (``@workflow`` / ``@step`` /
``RunContext.request_info`` / ``FileCheckpointStorage``), per
ADR-002-maf-workflow-functional-api and the package-pinning policy.

Contract rules implemented here:

- ``status.json`` and task frontmatter remain canonical.  Every state
  transition is written to the files by the steps themselves; workflow
  checkpoints under ``<plan_dir>/.checkpoints/`` are recovery mechanics and
  are always safe to delete.
- Step results must stay JSON-safe (plain dicts of str/bool/int) because the
  functional API replays the workflow function from a deterministic step
  cache that is serialised into checkpoints.
- The review gate pauses the run via ``ctx.request_info`` with the stable
  request id ``review:<task-id>``.  Supplying a verdict resumes through the
  checkpoint when one exists, and falls back to applying the verdict
  directly to the files when it does not.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from agent_framework import FileCheckpointStorage, RunContext, step, workflow

from orchestration import orchestrator as stages
from orchestration.agent_registry import build_agent
from orchestration.config import get_agent_config, get_orchestration_config
from orchestration.context_resolver import ResolutionError, resolve_task_context
from orchestration.models import PlanStatus, Task, TaskStatus, Verdict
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

WORKFLOW_NAME = "harness-task-run"
CHECKPOINT_DIRNAME = ".checkpoints"

_VERDICT_TRANSITIONS: dict[Verdict, TaskStatus] = {
    Verdict.PASS: TaskStatus.DONE,
    Verdict.REVISE: TaskStatus.PENDING,
    Verdict.FAIL: TaskStatus.BLOCKED,
}


# ---------------------------------------------------------------------------
# Steps (side effects live here; returns are JSON-safe dicts)
# ---------------------------------------------------------------------------


@step(name="select_task")
async def _select_task(config: Mapping[str, Any], plan_id: str) -> dict[str, Any]:
    """Select, gate, and claim the next pending task.

    Mirrors the legacy preflight path: reconcile drift, pick the first
    eligible pending task, enforce the validation-first dispatch gate and the
    agent preflight (refusals block the task and write ``.failure.md``), then
    claim it on both status surfaces.
    """
    orchestration_config = get_orchestration_config(config)
    plans_dir = Path(orchestration_config["plans_dir"])
    plan_dir = plans_dir / plan_id
    if not plan_dir.is_dir():
        raise FileNotFoundError(f"Plan directory not found: {plan_dir}")

    status = load_status(plan_dir)
    tasks_dir = plan_dir / "tasks"
    status = reconcile_plan_status(plan_dir, status)

    task = next_pending(plan_dir, status)
    if task is None:
        stages._print_no_pending_diagnostics(plan_id, plan_dir, status)
        return {"halt": True, "stage": "select", "reason": "no_pending_tasks"}

    print(f"[orchestrator] Picked task {task.id}: {task.title}")

    task_file = _find_task_file(tasks_dir, task.id)
    if task_file is None:
        raise FileNotFoundError(
            f"No task file found for task_id '{task.id}' in {tasks_dir}"
        )

    # Validation-first dispatch gate (WS0): presence + shape only.
    try:
        stages._validate_task_evidence(task, task_file)
    except Exception as exc:
        failure_path = stages._block_task_with_failure(
            task, status, task_file, stage="validation_gate", exc=exc
        )
        stages._print_failure_summary(task.id, "validation_gate", exc, failure_path)
        return {"halt": True, "stage": "validation_gate", "reason": str(exc)}

    try:
        stages._validate_agent_setup(config, task.agent)
    except Exception as exc:
        failure_path = stages._block_task_with_failure(
            task, status, task_file, stage="agent_preflight", exc=exc
        )
        stages._print_failure_summary(task.id, "agent_preflight", exc, failure_path)
        return {"halt": True, "stage": "agent_preflight", "reason": str(exc)}

    # Claim: frontmatter first, then status.json (reconcile can self-heal).
    task.status = TaskStatus.IN_PROGRESS
    status.tasks[task.id] = TaskStatus.IN_PROGRESS
    save_task(task, task_file)
    save_status(plan_dir, status)
    print(f"[orchestrator] Task {task.id} -> in_progress")

    return {
        "halt": False,
        "task_id": task.id,
        "title": task.title,
        "agent_role": task.agent,
        "task_file": str(task_file),
        "plan_dir": str(plan_dir),
    }


@step(name="resolve_context")
async def _resolve_context(
    config: Mapping[str, Any], selection: dict[str, Any]
) -> dict[str, Any]:
    """Resolve wiki-links for the claimed task and write ``.resolved.md``."""
    orchestration_config = get_orchestration_config(config)
    vault_path = Path(orchestration_config["vault_path"])
    token_budget = int(orchestration_config.get("default_token_budget", 4000))

    task_file = Path(selection["task_file"])
    plan_dir = Path(selection["plan_dir"])
    status = load_status(plan_dir)
    task = load_task(task_file)

    try:
        resolved_context, report = resolve_task_context(
            task_file, vault_path, token_budget
        )
        resolved_path = task_file.with_name(f"{task_file.stem}.resolved.md")
        resolved_path.write_text(resolved_context, encoding="utf-8")
        print(f"[orchestrator] Resolved context written to {resolved_path.name}")
        if report.truncation_applied:
            print(
                f"  [warn] Budget truncation applied; dropped: {report.omitted_links}"
            )
        return {"halt": False, "resolved_path": str(resolved_path)}
    except ResolutionError as exc:
        logger.error(
            "Context resolution failed for task %s: %s", selection["task_id"], exc
        )
        failure_path = stages._block_task_with_failure(
            task, status, task_file, stage="context_resolution", exc=exc
        )
        stages._print_failure_summary(
            selection["task_id"], "context_resolution", exc, failure_path
        )
        return {"halt": True, "stage": "context_resolution", "reason": str(exc)}
    except Exception as exc:
        failure_path = stages._block_task_with_failure(
            task, status, task_file, stage="resolved_context_write", exc=exc
        )
        stages._print_failure_summary(
            selection["task_id"], "resolved_context_write", exc, failure_path
        )
        return {"halt": True, "stage": "resolved_context_write", "reason": str(exc)}


@step(name="dispatch_agent")
async def _dispatch_agent(
    config: Mapping[str, Any],
    selection: dict[str, Any],
    resolved: dict[str, Any],
    run_options: dict[str, Any],
) -> dict[str, Any]:
    """Dispatch the agent, write output/trace artifacts, transition to review."""
    task_file = Path(selection["task_file"])
    plan_dir = Path(selection["plan_dir"])
    tasks_dir = task_file.parent
    stem = task_file.stem
    agent_role = selection["agent_role"]
    status = load_status(plan_dir)
    task = load_task(task_file)

    stage = "agent_setup"
    try:
        agent = await build_agent(config, agent_role)
        agent_config = get_agent_config(config, agent_role)
        temperature = float(agent_config.get("temperature", 0.3))
        options: dict[str, Any] = {"temperature": temperature}
        if run_options.get("show_reasoning"):
            options["think"] = True

        print(
            f"[orchestrator] Dispatching to '{agent_role}' agent "
            f"(model: {agent_config['model']})"
        )

        stage = "agent_invocation"
        output_text, trace_content = await stages._invoke_agent(
            agent,
            Path(resolved["resolved_path"]).read_text(encoding="utf-8"),
            options,
            agent_role=agent_role,
            stream=bool(run_options.get("stream", False)),
            show_reasoning=bool(run_options.get("show_reasoning", False)),
            heartbeat_seconds=float(run_options.get("heartbeat_seconds", 15.0)),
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
        return {
            "halt": False,
            "output_path": str(output_path),
            "trace_path": str(trace_path),
        }
    except (KeyboardInterrupt, Exception) as exc:  # noqa: BLE001
        failure_path = stages._block_task_with_failure(
            task, status, task_file, stage=stage, exc=exc
        )
        stages._print_failure_summary(selection["task_id"], stage, exc, failure_path)
        if isinstance(exc, KeyboardInterrupt):
            raise
        return {"halt": True, "stage": stage, "reason": str(exc)}


@step(name="finalize_task")
async def _finalize_task(
    selection: dict[str, Any],
    verdict_value: str,
    feedback_body: str | None,
) -> dict[str, Any]:
    """Apply the review verdict to the canonical file surfaces."""
    return apply_verdict(
        Path(selection["task_file"]),
        Path(selection["plan_dir"]),
        verdict_value,
        feedback_body=feedback_body,
    )


def apply_verdict(
    task_file: Path,
    plan_dir: Path,
    verdict_value: str,
    *,
    feedback_body: str | None = None,
) -> dict[str, Any]:
    """Write the feedback artifact and transition both status surfaces.

    Shared by the workflow finalize step and the no-checkpoint fallback so a
    verdict can always be applied even when runtime state is gone.
    """
    verdict = Verdict(verdict_value)
    status = load_status(plan_dir)
    task = load_task(task_file)

    feedback_path = task_file.with_name(f"{task_file.stem}.feedback.md")
    iteration = 1
    if feedback_path.exists():
        try:
            import frontmatter

            previous = frontmatter.load(str(feedback_path))
            iteration = int(previous.metadata.get("iteration", 0)) + 1
        except Exception:  # noqa: BLE001 — malformed feedback never blocks a verdict
            iteration = 1

    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    body = feedback_body or "(no feedback body provided)"
    feedback_path.write_text(
        "---\n"
        f"task_id: '{task.id}'\n"
        f"verdict: {verdict.value}\n"
        f"iteration: {iteration}\n"
        "---\n\n"
        f"# Review — task {task.id} (iteration {iteration})\n\n"
        f"**Verdict:** {verdict.value}\n"
        f"**Recorded:** {recorded_at}\n\n"
        f"{body}\n",
        encoding="utf-8",
    )

    new_status = _VERDICT_TRANSITIONS[verdict]
    task.status = new_status
    status.tasks[task.id] = new_status
    save_task(task, task_file)
    save_status(plan_dir, status)
    print(
        f"[orchestrator] Task {task.id} -> {new_status.value} "
        f"(verdict: {verdict.value}, feedback: {feedback_path.name})"
    )
    return {
        "halt": False,
        "task_id": task.id,
        "verdict": verdict.value,
        "final_status": new_status.value,
        "feedback_path": str(feedback_path),
    }


# ---------------------------------------------------------------------------
# Workflow assembly and public runners
# ---------------------------------------------------------------------------


def _checkpoint_storage(plan_dir: Path) -> FileCheckpointStorage:
    return FileCheckpointStorage(plan_dir / CHECKPOINT_DIRNAME)


def build_task_workflow(
    config: Mapping[str, Any],
    plan_dir: Path,
    *,
    run_options: dict[str, Any] | None = None,
):
    """Build the per-plan task workflow with checkpointing under the plan dir."""
    options = run_options or {}
    storage = _checkpoint_storage(plan_dir)

    @workflow(name=WORKFLOW_NAME, checkpoint_storage=storage)
    async def harness_task_run(plan_id: str, ctx: RunContext) -> dict[str, Any]:
        selection = await _select_task(config, plan_id)
        if selection["halt"]:
            return selection

        resolved = await _resolve_context(config, selection)
        if resolved["halt"]:
            return resolved

        dispatched = await _dispatch_agent(config, selection, resolved, options)
        if dispatched["halt"]:
            return dispatched

        # Review gate: pause for the frontier/human verdict (HITL).
        verdict_value = await ctx.request_info(
            {
                "task_id": selection["task_id"],
                "title": selection["title"],
                "output_path": dispatched["output_path"],
                "instruction": (
                    "Review the agent output against the task's acceptance "
                    "criteria and respond with one of: pass | revise | fail."
                ),
            },
            response_type=str,
            request_id=f"review:{selection['task_id']}",
        )

        return await _finalize_task(
            selection, str(verdict_value).strip().lower(), options.get("feedback_body")
        )

    return harness_task_run


async def execute_plan_task(
    config: Mapping[str, Any],
    plan_id: str,
    *,
    stream: bool = False,
    show_reasoning: bool = False,
    heartbeat_seconds: float = 15.0,
) -> None:
    """Run the workflow for the next pending task, pausing at the review gate.

    The process exits after the gate pauses; the pending request survives in
    the checkpoint and ``status.json`` shows the task in ``review`` — resume
    with ``resume_plan_task`` (CLI: ``--task-id N --verdict pass|revise|fail``).
    """
    orchestration_config = get_orchestration_config(config)
    plan_dir = Path(orchestration_config["plans_dir"]) / plan_id
    if not plan_dir.is_dir():
        raise FileNotFoundError(f"Plan directory not found: {plan_dir}")

    run_options = {
        "stream": stream,
        "show_reasoning": show_reasoning,
        "heartbeat_seconds": heartbeat_seconds,
    }
    wf = build_task_workflow(config, plan_dir, run_options=run_options)
    result = await wf.run(plan_id)

    pending = result.get_request_info_events()
    if pending:
        for event in pending:
            request_id = getattr(event, "request_id", "?")
            task_id = request_id.split(":", 1)[1] if ":" in request_id else "?"
            print(
                f"[orchestrator] Review gate open for task {task_id} "
                f"(request_id: {request_id}).\n"
                f"  Resume with: python -m orchestration --plan-id {plan_id} "
                f"--task-id {task_id} --verdict pass|revise|fail"
            )
        return

    # Run finished without pausing (halt path or finalize) — checkpoints for
    # this plan are now stale recovery state; files are canonical.  Clear them.
    _clear_checkpoints(plan_dir)


async def resume_plan_task(
    config: Mapping[str, Any],
    plan_id: str,
    task_id: str,
    verdict_value: str,
    *,
    feedback_body: str | None = None,
) -> dict[str, Any]:
    """Resume the paused review gate with a verdict.

    Prefers checkpoint resume (full workflow replay semantics); falls back to
    applying the verdict directly to the canonical files when no usable
    checkpoint exists — checkpoints are disposable, the files are not.
    """
    orchestration_config = get_orchestration_config(config)
    plan_dir = Path(orchestration_config["plans_dir"]) / plan_id
    tasks_dir = plan_dir / "tasks"
    task_file = _find_task_file(tasks_dir, task_id)
    if task_file is None:
        raise FileNotFoundError(
            f"No task file found for task_id '{task_id}' in {tasks_dir}"
        )

    current = load_task(task_file)
    if current.status != TaskStatus.REVIEW:
        raise ValueError(
            f"Task {task_id} is '{current.status.value}', not 'review'; "
            "only tasks awaiting review accept a verdict."
        )

    storage = _checkpoint_storage(plan_dir)
    checkpoint = None
    try:
        checkpoint = await storage.get_latest(workflow_name=WORKFLOW_NAME)
    except TypeError:
        checkpoint = await storage.get_latest()
    except Exception:  # noqa: BLE001 — unreadable checkpoints are disposable
        logger.exception("Failed to read checkpoints; using file-direct fallback")

    if checkpoint is not None:
        checkpoint_id = getattr(checkpoint, "checkpoint_id", None) or getattr(
            checkpoint, "id", None
        )
        try:
            wf = build_task_workflow(
                config, plan_dir, run_options={"feedback_body": feedback_body}
            )
            result = await wf.run(
                checkpoint_id=checkpoint_id,
                responses={f"review:{task_id}": verdict_value},
            )
            outputs = result.get_outputs()
            _clear_checkpoints(plan_dir)
            if outputs:
                return outputs[-1]
            return {"halt": False, "task_id": task_id, "verdict": verdict_value}
        except Exception:  # noqa: BLE001
            logger.exception(
                "Checkpoint resume failed for task %s; applying verdict "
                "directly to files (checkpoints are recovery mechanics only)",
                task_id,
            )

    outcome = apply_verdict(
        task_file, plan_dir, verdict_value, feedback_body=feedback_body
    )
    _clear_checkpoints(plan_dir)
    return outcome


def _clear_checkpoints(plan_dir: Path) -> None:
    """Delete stale checkpoints; status.json/frontmatter are the truth."""
    checkpoint_dir = plan_dir / CHECKPOINT_DIRNAME
    if not checkpoint_dir.is_dir():
        return
    for path in checkpoint_dir.glob("*.json"):
        try:
            path.unlink()
        except OSError:
            logger.warning("Could not delete stale checkpoint %s", path)
