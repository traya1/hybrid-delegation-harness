"""Git operations — branch creation, scope validation, and commits."""

from __future__ import annotations

from pathlib import Path

from orchestration.models import Task


def create_task_branch(task: Task) -> str:
    """Create a branch named task/{id}-{slug} from latest main."""
    # TODO: Implement branch creation
    raise NotImplementedError


def validate_changes(task: Task) -> list[str]:
    """Check that agent changes stay within the declared file scope.

    Returns a list of file paths that violate the scope.
    """
    # TODO: Implement scope validation
    raise NotImplementedError


def commit_task(task: Task, message: str) -> None:
    """Stage and commit scoped changes for a task."""
    # TODO: Implement scoped commit
    raise NotImplementedError
