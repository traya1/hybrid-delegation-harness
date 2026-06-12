"""Pydantic models for task files, feedback, and plan status."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    DONE = "done"
    BLOCKED = "blocked"


class Verdict(str, Enum):
    PASS = "pass"
    REVISE = "revise"
    FAIL = "fail"


class Task(BaseModel):
    id: str
    title: str
    status: TaskStatus = TaskStatus.PENDING
    agent: str = "dev"
    depends_on: list[str] = Field(default_factory=list)
    files_touched: list[str] = Field(default_factory=list)
    new_files_allowed: list[str] = Field(default_factory=list)
    # Validate-before-execute evidence citations (see AGENTS.md and the
    # validation skill).  Normative shape: non-empty list of non-empty
    # citation strings.  Typed ``Any`` deliberately so malformed frontmatter
    # still loads and the orchestrator's dispatch gate can refuse it with a
    # durable .failure.md artifact instead of crashing at parse time.
    validated_refs: Any = Field(default_factory=list)
    body: str = Field(default="", exclude=True)

    @field_validator("depends_on", mode="before")
    @classmethod
    def normalize_dependency_ids(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        return [f"{item:03d}" if isinstance(item, int) else item for item in value]


class Feedback(BaseModel):
    task_id: str
    verdict: Verdict
    iteration: int = 1


class PlanStatus(BaseModel):
    """Machine-readable state tracker for a plan (status.json)."""

    plan_id: str
    tasks: dict[str, TaskStatus] = Field(default_factory=dict)
