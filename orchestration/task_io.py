"""Task file and status.json I/O for the orchestration layer."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Optional

import frontmatter

from orchestration.models import PlanStatus, Task, TaskStatus

logger = logging.getLogger(__name__)

# Reconciliation precedence: when frontmatter and status.json disagree, the
# value with the higher rank wins. ``done`` is terminal-success and beats
# everything (including ``blocked``) so a manually-completed task can be
# closed without first un-blocking it. ``blocked`` is sticky against any
# non-``done`` value because it signals manual intervention is required.
_STATUS_PRECEDENCE: dict[TaskStatus, int] = {
    TaskStatus.PENDING: 0,
    TaskStatus.IN_PROGRESS: 1,
    TaskStatus.REVIEW: 2,
    TaskStatus.BLOCKED: 3,
    TaskStatus.DONE: 4,
}

# Filename patterns that are siblings of a task but are not task files.
_ARTIFACT_SUFFIXES = (
    ".eval.md",
    ".failure.md",
    ".feedback.md",
    ".output.md",
    ".resolved.md",
    ".trace.md",
    ".validation.md",
)


def load_task(path: Path, status_override: Optional[TaskStatus] = None) -> Task:
    """Parse a task markdown file into a Task model.

    Frontmatter fields map directly to Task model fields. The raw markdown
    body after frontmatter is stored on Task.body.  If *status_override* is
    given it replaces the status found in frontmatter; this is used to overlay
    the authoritative runtime value from status.json.
    """
    post = frontmatter.load(str(path))
    data = dict(post.metadata)
    if status_override is not None:
        data["status"] = status_override.value
    task = Task.model_validate(data)
    task.body = post.content
    return task


def save_task(task: Task, path: Path) -> None:
    """Rewrite a task file, updating the frontmatter status field.

    Only the *status* field is updated.  All other frontmatter values and
    the full markdown body are preserved verbatim.
    """
    post = frontmatter.load(str(path))
    post.metadata["status"] = task.status.value
    path.write_text(frontmatter.dumps(post), encoding="utf-8")


def load_status(plan_dir: Path) -> PlanStatus:
    """Load status.json for the given plan directory.

    If status.json does not exist, returns a PlanStatus with no tasks so
    the caller can start fresh.
    """
    status_path = plan_dir / "status.json"
    if not status_path.exists():
        plan_id = plan_dir.name
        return PlanStatus(plan_id=plan_id, tasks={})
    raw = json.loads(status_path.read_text(encoding="utf-8"))
    return PlanStatus.model_validate(raw)


def save_status(plan_dir: Path, status: PlanStatus) -> None:
    """Persist a PlanStatus snapshot to status.json."""
    status_path = plan_dir / "status.json"
    status_path.write_text(
        json.dumps(status.model_dump(), indent=2, default=_json_default),
        encoding="utf-8",
    )


def reconcile_plan_status(plan_dir: Path, status: PlanStatus) -> PlanStatus:
    """Reconcile drift between task frontmatter and status.json.

    Walks every task ID registered in *status* and compares the in-memory
    PlanStatus value against the status field in the corresponding primary
    task file's frontmatter.  When they disagree, the more-advanced value
    wins per ``_STATUS_PRECEDENCE`` and both surfaces are rewritten so the
    next read sees a consistent state.  Tasks whose primary file cannot be
    located are skipped with a warning.

    Returns the (possibly updated) PlanStatus.  Mutations to status.json and
    individual task files happen as a side effect; callers may use the
    returned value or rely on the in-place mutation of *status.tasks*.
    """
    tasks_dir = plan_dir / "tasks"
    if not tasks_dir.is_dir():
        return status

    drifted = False
    for task_id, json_status in list(status.tasks.items()):
        path = _find_task_file(tasks_dir, task_id)
        if path is None:
            logger.warning(
                "reconcile: no primary task file for id '%s' in %s",
                task_id,
                tasks_dir,
            )
            continue

        # Read frontmatter status without overlaying status.json.
        task = load_task(path)
        fm_status = task.status
        if fm_status == json_status:
            continue

        winner = (
            fm_status
            if _STATUS_PRECEDENCE[fm_status] >= _STATUS_PRECEDENCE[json_status]
            else json_status
        )
        logger.warning(
            "reconcile: task %s drift detected (frontmatter=%s, status.json=%s); "
            "advancing both to %s",
            task_id,
            fm_status.value,
            json_status.value,
            winner.value,
        )

        if winner != fm_status:
            task.status = winner
            save_task(task, path)
        if winner != json_status:
            status.tasks[task_id] = winner
            drifted = True

    if drifted:
        save_status(plan_dir, status)

    return status


def _json_default(obj: object) -> str:
    """Fallback serialiser for TaskStatus enums."""
    if isinstance(obj, TaskStatus):
        return obj.value
    raise TypeError(f"Object of type {type(obj)} is not JSON serialisable")


def next_pending(plan_dir: Path, status: PlanStatus) -> Optional[Task]:
    """Return the first eligible task to execute, or None.

    Eligibility requires:
    - status in status.json is ``pending``
    - every task in ``depends_on`` has status ``done`` in status.json
    - the task file is a primary task file (not a generated sibling artifact)

    Tasks are considered in stable ascending task-id order derived from the
    task IDs registered in status.json.
    """
    tasks_dir = plan_dir / "tasks"
    if not tasks_dir.is_dir():
        return None

    done_ids = {
        task_id
        for task_id, task_status in status.tasks.items()
        if task_status == TaskStatus.DONE
    }

    # Walk task IDs in sorted order so ordering is deterministic.
    pending_ids = sorted(
        task_id
        for task_id, task_status in status.tasks.items()
        if task_status == TaskStatus.PENDING
    )

    for task_id in pending_ids:
        path = _find_task_file(tasks_dir, task_id)
        if path is None:
            continue
        task = load_task(path, status_override=TaskStatus.PENDING)
        if all(dep in done_ids for dep in task.depends_on):
            return task

    return None


def _find_task_file(tasks_dir: Path, task_id: str) -> Optional[Path]:
    """Return the primary task markdown file for *task_id*, or None.

    Skips any file whose name contains an artifact-suffix pattern so that
    feedback, output, and resolved-context siblings are never mistaken for
    task definitions.
    """
    pattern = re.compile(rf"^{re.escape(task_id)}-.*\.md$")
    for path in sorted(tasks_dir.glob("*.md")):
        name = path.name
        if any(name.endswith(suffix) for suffix in _ARTIFACT_SUFFIXES):
            continue
        if pattern.match(name):
            return path
    return None
