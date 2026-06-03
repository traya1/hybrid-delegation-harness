"""Review agent — packages diffs into structured summaries for frontier review."""

from __future__ import annotations

from pathlib import Path

from orchestration.models import Task


def package_review_context(task: Task, diff: str) -> str:
    """Assemble a structured summary of task + diff for frontier model review."""
    # TODO: Implement diff packaging
    raise NotImplementedError
