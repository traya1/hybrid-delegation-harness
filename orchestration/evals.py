"""Per-run acceptance scoring (WS6 evaluation workflows).

Two layers, both file-based:

1. **Deterministic checks** — pure functions over the plan directory
   (frontmatter schema, validation evidence shape, artifact presence,
   wiki-link resolution, files_touched scope).  Fully offline.
2. **LLM judge** — scores ``.output.md`` against the task's acceptance
   criteria using a local OpenAI-compatible endpoint (Ollama ``/v1`` by
   default; any ``base_url`` works, so an Azure OpenAI judge is a config
   change).  Binary pass/fail with required rationale — small local judges
   are noisy, so anything mechanical belongs in layer 1.

Results are written as sibling artifacts ``NNN-<task>.eval.md`` (human
review) and ``NNN-<task>.eval.json`` (machine consumption), per the
data-model note.  No first-class Python eval API exists in agent-framework
for file artifacts (``evaluate_workflow`` targets live workflow runs), which
is why this thin runner exists.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from orchestration.config import get_orchestration_config
from orchestration.models import Task
from orchestration.task_io import _find_task_file, load_task

logger = logging.getLogger(__name__)

DEFAULT_JUDGE_BASE_URL = "http://localhost:11434/v1"

_REQUIRED_ARTIFACTS = (".resolved.md", ".output.md", ".trace.md", ".validation.md")

_JUDGE_INSTRUCTIONS = (
    "You are a strict reviewer for an automated harness. Judge ONLY whether the"
    " agent output satisfies the task specification and its acceptance"
    " criteria. Respond with a single JSON object and nothing else:"
    ' {"verdict": "pass" | "fail", "rationale": "<2-5 sentences citing the'
    ' specification>"}'
)


def run_deterministic_checks(
    task_file: Path, vault_path: Path, repo_root: Path
) -> list[dict[str, Any]]:
    """Layer-1 checks. Each result: {name, passed, detail}."""
    checks: list[dict[str, Any]] = []

    # 1. Frontmatter schema parses into the Task model.
    task: Task | None = None
    try:
        task = load_task(task_file)
        checks.append(
            {"name": "frontmatter_schema", "passed": True, "detail": "Task model parses"}
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(
            {"name": "frontmatter_schema", "passed": False, "detail": str(exc)}
        )

    # 2. Validation evidence shape (same rule as the dispatch gate).
    if task is not None:
        from orchestration.orchestrator import _validate_task_evidence

        try:
            _validate_task_evidence(task, task_file)
            checks.append(
                {
                    "name": "validation_evidence",
                    "passed": True,
                    "detail": "validated_refs + .validation.md present and shaped",
                }
            )
        except ValueError as exc:
            checks.append(
                {"name": "validation_evidence", "passed": False, "detail": str(exc)}
            )

    # 3. Run artifacts present and non-empty.
    missing = [
        suffix
        for suffix in _REQUIRED_ARTIFACTS
        if not _artifact_nonempty(task_file, suffix)
    ]
    checks.append(
        {
            "name": "artifact_presence",
            "passed": not missing,
            "detail": "all run artifacts present"
            if not missing
            else f"missing or empty: {', '.join(missing)}",
        }
    )

    # 4. Wiki-links in the task body resolve against the vault.
    if task is not None:
        from orchestration.context_resolver import ResolutionError, resolve_task_context

        try:
            _, report = resolve_task_context(task_file, vault_path, 10**9)
            checks.append(
                {
                    "name": "wiki_link_resolution",
                    "passed": True,
                    "detail": f"resolved {len(report.resolved_links)} link(s)",
                }
            )
        except ResolutionError as exc:
            checks.append(
                {"name": "wiki_link_resolution", "passed": False, "detail": str(exc)}
            )

    # 5. files_touched entries point at real repo paths (scope shape check).
    if task is not None:
        bad_paths = [
            raw for raw in task.files_touched if not (repo_root / raw).exists()
        ]
        checks.append(
            {
                "name": "files_touched_scope",
                "passed": not bad_paths,
                "detail": "all declared paths exist"
                if not bad_paths
                else f"declared but missing: {', '.join(bad_paths)}",
            }
        )

    return checks


def _artifact_nonempty(task_file: Path, suffix: str) -> bool:
    artifact = task_file.with_name(f"{task_file.stem}{suffix}")
    try:
        return bool(artifact.read_text(encoding="utf-8").strip())
    except OSError:
        return False


async def judge_output(
    task_file: Path, judge_config: Mapping[str, Any]
) -> dict[str, Any]:
    """Layer-2: binary pass/fail + rationale from an OpenAI-compatible judge."""
    model = str(judge_config.get("model", ""))
    base_url = str(judge_config.get("base_url", DEFAULT_JUDGE_BASE_URL))
    if not model:
        return {"verdict": "skipped", "error": "no eval.judge.model configured"}

    spec = task_file.read_text(encoding="utf-8")
    output_path = task_file.with_name(f"{task_file.stem}.output.md")
    try:
        output = output_path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"verdict": "skipped", "error": f"no output artifact: {exc}"}

    prompt = (
        "## Task specification (with acceptance criteria)\n\n"
        f"{spec}\n\n"
        "## Agent output under review\n\n"
        f"{output}\n"
    )

    try:
        from agent_framework.openai import OpenAIChatClient

        client = OpenAIChatClient(
            model=model,
            base_url=base_url,
            api_key=str(judge_config.get("api_key", "not-needed-locally")),
        )
        agent = client.as_agent(name="eval-judge", instructions=_JUDGE_INSTRUCTIONS)
        result = await agent.run(prompt)
        text = result.text if hasattr(result, "text") else str(result)
        parsed = _parse_judge_response(text)
        parsed.update({"model": model, "base_url": base_url})
        return parsed
    except Exception as exc:  # noqa: BLE001 — judge unavailability must not crash evals
        logger.warning("Judge call failed: %s", exc)
        return {
            "verdict": "skipped",
            "error": f"{type(exc).__name__}: {exc}",
            "model": model,
            "base_url": base_url,
        }


def _parse_judge_response(text: str) -> dict[str, Any]:
    """Parse the judge's JSON verdict, tolerating fenced/embedded JSON."""
    candidate = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", candidate, re.DOTALL)
    if fence:
        candidate = fence.group(1)
    else:
        embedded = re.search(r"\{.*\}", candidate, re.DOTALL)
        if embedded:
            candidate = embedded.group(0)
    try:
        data = json.loads(candidate)
        verdict = str(data.get("verdict", "")).lower()
        if verdict not in ("pass", "fail"):
            raise ValueError(f"non-binary verdict: {verdict!r}")
        return {
            "verdict": verdict,
            "rationale": str(data.get("rationale", "")).strip() or "(no rationale)",
        }
    except (json.JSONDecodeError, ValueError) as exc:
        return {
            "verdict": "unparseable",
            "error": str(exc),
            "raw_response": text[:2000],
        }


async def evaluate_task(
    config: Mapping[str, Any],
    plan_id: str,
    task_id: str,
    *,
    skip_judge: bool = False,
) -> dict[str, Any]:
    """Evaluate one task's run artifacts; write .eval.md/.eval.json siblings."""
    orchestration_config = get_orchestration_config(config)
    plans_dir = Path(orchestration_config["plans_dir"])
    vault_path = Path(orchestration_config["vault_path"])
    # plans_dir is <repo>/local-delegation-framework/plans (absolute after
    # load_config); the repo root is therefore two levels up — cwd-independent.
    repo_root = plans_dir.parent.parent

    plan_dir = plans_dir / plan_id
    task_file = _find_task_file(plan_dir / "tasks", task_id)
    if task_file is None:
        raise FileNotFoundError(
            f"No task file found for task_id '{task_id}' in {plan_dir / 'tasks'}"
        )

    checks = run_deterministic_checks(task_file, vault_path, repo_root)
    deterministic_passed = all(check["passed"] for check in checks)

    judge: dict[str, Any]
    if skip_judge:
        judge = {"verdict": "skipped", "error": "judge disabled (--no-judge)"}
    else:
        judge = await judge_output(task_file, (config.get("eval") or {}).get("judge") or {})

    summary = {
        "plan_id": plan_id,
        "task_id": task_id,
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "deterministic_passed": deterministic_passed,
        "checks": checks,
        "judge": judge,
    }

    json_path = task_file.with_name(f"{task_file.stem}.eval.json")
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md_path = task_file.with_name(f"{task_file.stem}.eval.md")
    md_path.write_text(_render_eval_markdown(summary), encoding="utf-8")
    print(f"[eval] Wrote {md_path.name} and {json_path.name}")
    return summary


def _render_eval_markdown(summary: Mapping[str, Any]) -> str:
    lines = [
        f"# Evaluation — task {summary['task_id']} ({summary['plan_id']})",
        "",
        f"**Evaluated:** {summary['evaluated_at']}",
        f"**Deterministic layer:** {'pass' if summary['deterministic_passed'] else 'FAIL'}",
        "",
        "## Deterministic checks",
        "",
        "| Check | Result | Detail |",
        "| --- | --- | --- |",
    ]
    for check in summary["checks"]:
        result = "pass" if check["passed"] else "**fail**"
        detail = str(check["detail"]).replace("\n", " ")[:200]
        lines.append(f"| {check['name']} | {result} | {detail} |")

    judge = summary["judge"]
    lines += ["", "## Judge verdict", ""]
    lines.append(f"**Verdict:** {judge.get('verdict', '?')}")
    if judge.get("model"):
        lines.append(f"**Judge model:** {judge['model']} ({judge.get('base_url', '')})")
    if judge.get("rationale"):
        lines += ["", "### Rationale", "", str(judge["rationale"])]
    if judge.get("error"):
        lines += ["", f"_Judge error: {judge['error']}_"]
    if judge.get("raw_response"):
        lines += ["", "### Raw response", "", "```text", str(judge["raw_response"]), "```"]
    lines.append("")
    return "\n".join(lines)
