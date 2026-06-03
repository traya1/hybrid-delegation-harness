"""Wiki-link resolution and token budgeting for task context assembly."""

from __future__ import annotations

import logging
import re
import unicodedata
import warnings
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Matches [[note]] and [[note#heading]] patterns.
_WIKI_LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")

# Markdown ATX heading: captures level (number of #) and text.
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)", re.MULTILINE)


@dataclass
class ResolutionReport:
    """Machine-readable record of what the resolver did."""

    resolved_links: list[str] = field(default_factory=list)
    omitted_links: list[str] = field(default_factory=list)
    truncation_applied: bool = False
    char_budget_used: int = 0
    failures: list[str] = field(default_factory=list)

    @property
    def has_failures(self) -> bool:
        return bool(self.failures)


class ResolutionError(Exception):
    """Raised when a hard pre-dispatch failure is encountered."""


def resolve_task_context(
    task_path: Path,
    vault_path: Path,
    token_budget: int,
) -> tuple[str, ResolutionReport]:
    """Resolve wiki-links in a task body into inline content.

    Parses all ``[[note]]`` and ``[[note#heading]]`` references found in the
    task body, inlines the referenced vault content as numbered context blocks
    appended to the body, and enforces a character budget derived from
    *token_budget* × 4.

    Returns ``(resolved_context, report)`` where *resolved_context* is a
    self-contained markdown prompt and *report* is a ``ResolutionReport``
    describing what was resolved, omitted, or truncated.

    Raises ``ResolutionError`` for any hard pre-dispatch failure:
    - *token_budget* is zero or negative
    - a referenced note does not exist under *vault_path*
    - a referenced heading slug does not exist in the target note
    """
    if token_budget <= 0:
        raise ResolutionError(f"token_budget must be positive, got {token_budget}")

    char_budget = token_budget * 4
    report = ResolutionReport()

    # Load the task and scan its body for wiki-links. We deliberately scan
    # the body (not the raw file) so frontmatter values are never picked up
    # as link references.
    from orchestration.task_io import load_task  # local import to avoid circular

    task = load_task(task_path)
    body = task.body

    seen: set[str] = set()
    links: list[str] = []
    for match in _WIKI_LINK_RE.finditer(body):
        raw = match.group(1)
        if raw not in seen:
            seen.add(raw)
            links.append(raw)

    # The task's plan dir is two levels up from the task file:
    # plans/<plan_id>/tasks/<task>.md -> plans/<plan_id>/
    plan_dir = task_path.parent.parent

    # Resolve each link, preferring plan-local notes over vault notes.
    context_blocks: list[tuple[str, str]] = []  # (label, content)
    for raw_link in links:
        note_name, heading_slug = _parse_link(raw_link)
        note_path = _resolve_note_path(vault_path, note_name, plan_dir)
        if note_path is None:
            msg = (
                f"Note not found: '{note_name}' "
                f"(searched plan dir '{plan_dir}' and vault '{vault_path}'; "
                f"referenced as [[{raw_link}]])"
            )
            report.failures.append(msg)
            continue

        note_text = note_path.read_text(encoding="utf-8")

        if heading_slug:
            section = _extract_section(note_text, heading_slug)
            if section is None:
                msg = (
                    f"Heading '#{heading_slug}' not found in '{note_name}' "
                    f"(referenced as [[{raw_link}]])"
                )
                report.failures.append(msg)
                continue
            label = f"[[{note_name}#{heading_slug}]]"
            context_blocks.append((label, section))
        else:
            label = f"[[{note_name}]]"
            context_blocks.append((label, note_text))

        report.resolved_links.append(raw_link)

    if report.has_failures:
        raise ResolutionError(
            "Context resolution failed with hard failures:\n"
            + "\n".join(f"  - {f}" for f in report.failures)
        )

    # Assemble: task body first, then numbered reference blocks.
    assembled_parts = [body]
    for i, (label, content) in enumerate(context_blocks, start=1):
        block = f"\n\n---\n\n**Context block {i}: {label}**\n\n{content}"
        assembled_parts.append(block)

    assembled = "".join(assembled_parts)

    # Enforce char budget by dropping lowest-priority (last) blocks first.
    if len(assembled) > char_budget:
        report.truncation_applied = True
        warnings.warn(
            f"Assembled context ({len(assembled)} chars) exceeds budget "
            f"({char_budget} chars); dropping lowest-priority blocks.",
            stacklevel=2,
        )
        # Keep body; drop trailing context blocks until under budget.
        kept_blocks: list[tuple[str, str]] = list(context_blocks)
        while kept_blocks:
            candidate = body + "".join(
                f"\n\n---\n\n**Context block {i}: {lbl}**\n\n{cnt}"
                for i, (lbl, cnt) in enumerate(kept_blocks, start=1)
            )
            if len(candidate) <= char_budget:
                assembled = candidate
                break
            omitted_label, _ = kept_blocks.pop()
            report.omitted_links.append(omitted_label)
            logger.warning("Dropped context block due to budget: %s", omitted_label)
        else:
            # Even body alone is over budget — truncate the body tail.
            assembled = body[:char_budget]
            logger.warning(
                "Task body alone exceeds char budget; body truncated to %d chars.",
                char_budget,
            )

    report.char_budget_used = len(assembled)
    return assembled, report


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_link(raw: str) -> tuple[str, str]:
    """Split ``note#heading`` into ``(note, heading_slug)``.

    The heading part is already expected to be a slug (as authored in vault
    notes).  Returns ``(note, "")`` when no anchor is present.
    """
    if "#" in raw:
        note, heading = raw.split("#", 1)
        return note.strip(), heading.strip()
    return raw.strip(), ""


def _resolve_note_path(
    vault_path: Path, note_name: str, plan_dir: Path | None = None
) -> Path | None:
    """Locate a note by name.

    Lookup order:
    1. Recursive search under *plan_dir* (project-scoped notes), skipping the
       ``tasks/`` subdirectory so task files cannot masquerade as references.
       On ambiguity within the plan dir the first hit (depth-first) wins and
       the collision is logged.
    2. Flat lookup under *vault_path* (harness-wide notes), preserving the
       legacy ``vault/<name>`` prefix-stripping behaviour.

    Returns ``None`` when not found in either location.
    """
    # Strip leading "vault/" prefix used in links like [[vault/README]].
    # When present, this is an explicit request for a vault note: skip the
    # plan-dir search entirely.
    forced_vault = note_name.lower().startswith("vault/")
    if forced_vault:
        note_name = note_name[len("vault/"):]
    else:
        if plan_dir is not None and plan_dir.is_dir():
            matches: list[Path] = []
            target = f"{note_name}.md"
            for candidate in plan_dir.rglob(target):
                # Skip notes under tasks/ -- those are task files, not refs.
                if "tasks" in candidate.relative_to(plan_dir).parts:
                    continue
                matches.append(candidate)
            if matches:
                if len(matches) > 1:
                    logger.info(
                        "Multiple plan-local matches for '%s'; using %s (others: %s)",
                        note_name,
                        matches[0],
                        [str(p) for p in matches[1:]],
                    )
                return matches[0]

    candidate = vault_path / f"{note_name}.md"
    if candidate.is_file():
        return candidate
    return None


def _slugify(heading_text: str) -> str:
    """Convert a heading text to its GitHub/Obsidian-style anchor slug.

    Rules:
    - Lowercase
    - Spaces become hyphens
    - Strip leading/trailing punctuation that wouldn't appear in a slug
    - Remove characters that are neither alphanumeric, hyphen, nor space
    """
    # Normalise unicode to composed form.
    text = unicodedata.normalize("NFC", heading_text)
    text = text.lower()
    # Remove inline markup characters common in headings.
    text = re.sub(r"[`*_\[\]()#]", "", text)
    # Replace whitespace runs with a single hyphen.
    text = re.sub(r"\s+", "-", text)
    # Strip remaining non-slug characters.
    text = re.sub(r"[^a-z0-9\-]", "", text)
    # Collapse repeated hyphens and strip leading/trailing.
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text


def _extract_section(note_text: str, heading_slug: str) -> str | None:
    """Extract the content of the section matching *heading_slug*.

    Returns the text from the matched heading line to (but not including) the
    next heading of the same or higher level.  Returns ``None`` when no
    matching heading is found.
    """
    lines = note_text.splitlines(keepends=True)
    start_index: int | None = None
    start_level: int | None = None

    for i, line in enumerate(lines):
        m = _HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            slug = _slugify(m.group(2))
            if start_index is None:
                if slug == heading_slug:
                    start_index = i
                    start_level = level
            else:
                # Stop at the next heading of the same or higher level.
                if level <= start_level:  # type: ignore[operator]
                    return "".join(lines[start_index:i]).rstrip()

    if start_index is not None:
        return "".join(lines[start_index:]).rstrip()

    return None
