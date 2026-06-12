"""Identity→toolset registry (WS3).

Maps named toolsets in ``config.yaml`` to concrete tool lists for agent
identities.  MAF Python has no first-class local ToolSet class — agents take
``tools=[...]`` — so this registry is the harness's config indirection layer:
adding or removing a tool for an identity is a config-only change.

Config shape::

    toolsets:
      local-dev:
        approval_policy: auto_approve   # auto_approve | deny | interactive
        buckets: [files, git, shell, vault, web, db]
        mcp_servers:
          - name: gitlab
            url: http://localhost:8009/mcp
            enabled: false

    agents:
      dev:
        toolset: local-dev

Rules:

- **Mandatory members** (validate-before-execute, WS0): every resolved
  toolset includes the Microsoft Learn MCP and Context7 MCP so unattended
  agents can satisfy the validation policy.  These cannot be configured out;
  their URLs can be overridden under ``validation_mcp:`` if the defaults move.
- **Approval policy** governs mutating local tools.  In batch mode
  (``ORCHESTRATOR_MODE`` unset or ``batch``) ``interactive`` degrades to
  ``deny`` because nobody can answer a prompt; destructive shell patterns are
  refused under every policy.
- A toolset entry may later declare ``type: foundry_toolbox`` resolving to a
  Foundry Toolbox MCP endpoint with zero changes for registry consumers; the
  type is reserved and rejected with a clear error until that lands.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Callable, Mapping

logger = logging.getLogger(__name__)

LEARN_MCP_URL = "https://learn.microsoft.com/api/mcp"
CONTEXT7_MCP_URL = "https://mcp.context7.com/mcp"

KNOWN_BUCKETS = ("files", "git", "shell", "vault", "web", "db")
_UNIMPLEMENTED_BUCKETS = {
    "web": "web search/browse has no local implementation yet (interactive DevUI only)",
    "db": "db/SQL bucket is a placeholder until the data-model work lands",
}

_POLICIES = ("auto_approve", "deny", "interactive")

# Shell fragments that are never allowed from an agent, under any policy.
_DENIED_SHELL_PATTERNS = re.compile(
    r"(?:^|[\s;|&])(rm|del|rmdir|rd|format|mkfs|shutdown|reboot|sudo)\b"
    r"|git\s+push|git\s+reset\s+--hard|git\s+clean|--force\b|-fr?\b.*\brm\b",
    re.IGNORECASE,
)


class ToolApprovalDenied(PermissionError):
    """Raised when a tool invocation is refused by the toolset policy."""


def _mode() -> str:
    return os.environ.get("ORCHESTRATOR_MODE", "batch").strip().lower()


def _effective_policy(policy: str) -> str:
    """Resolve the configured policy against the current run mode."""
    if policy == "interactive" and _mode() != "devui":
        return "deny"
    return policy


def _repo_root() -> Path:
    # config.yaml sits at the repo root; cwd for orchestrator runs is the root
    # (AppHost contract).  Fall back to this file's grandparent for safety.
    cwd = Path.cwd()
    if (cwd / "config.yaml").is_file():
        return cwd
    return Path(__file__).resolve().parent.parent


def _safe_repo_path(raw: str, root: Path) -> Path:
    """Resolve a repo-relative path, refusing traversal and .git access."""
    candidate = (root / raw).resolve()
    if not candidate.is_relative_to(root):
        raise ToolApprovalDenied(f"Path escapes the repository: {raw}")
    if ".git" in candidate.relative_to(root).parts:
        raise ToolApprovalDenied("Access to .git internals is not allowed")
    return candidate


def _guard_mutation(policy: str, operation: str) -> None:
    if _effective_policy(policy) == "deny":
        raise ToolApprovalDenied(
            f"Toolset policy '{policy}' denies mutating operation '{operation}' "
            f"in {_mode()} mode"
        )


def _run_git(args: list[str], root: Path) -> str:
    result = subprocess.run(  # noqa: S603 — fixed binary, validated argv
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )
    output = (result.stdout or "") + (result.stderr or "")
    return output.strip() or f"(exit code {result.returncode})"


# ---------------------------------------------------------------------------
# Capability bucket factories — each returns plain callables (MAF accepts
# Python functions as tools).
# ---------------------------------------------------------------------------


def _files_tools(policy: str, root: Path) -> list[Callable[..., Any]]:
    def read_repo_file(path: str) -> str:
        """Read a UTF-8 text file at a repository-relative path."""
        return _safe_repo_path(path, root).read_text(encoding="utf-8")

    def list_repo_dir(path: str = ".") -> str:
        """List entries in a repository-relative directory (dirs end with /)."""
        target = _safe_repo_path(path, root)
        entries = sorted(
            entry.name + ("/" if entry.is_dir() else "")
            for entry in target.iterdir()
        )
        return "\n".join(entries) or "(empty)"

    def write_repo_file(path: str, content: str) -> str:
        """Write UTF-8 text to a repository-relative path, creating parents."""
        _guard_mutation(policy, f"write_repo_file({path})")
        target = _safe_repo_path(path, root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} characters to {path}"

    return [read_repo_file, list_repo_dir, write_repo_file]


def _git_tools(policy: str, root: Path) -> list[Callable[..., Any]]:
    def git_status() -> str:
        """Show the current git status (short format)."""
        return _run_git(["status", "--short", "--branch"], root)

    def git_diff(path: str = "") -> str:
        """Show the working-tree diff, optionally limited to one path."""
        args = ["diff"]
        if path:
            args.append(str(_safe_repo_path(path, root).relative_to(root)))
        return _run_git(args, root)

    def git_create_branch(name: str) -> str:
        """Create and switch to a new branch (no remote operations)."""
        _guard_mutation(policy, f"git_create_branch({name})")
        if not re.fullmatch(r"[\w./-]+", name):
            raise ToolApprovalDenied(f"Invalid branch name: {name!r}")
        return _run_git(["switch", "-c", name], root)

    def git_commit(message: str) -> str:
        """Stage all tracked changes and commit. Push is never available."""
        _guard_mutation(policy, "git_commit")
        _run_git(["add", "-u"], root)
        return _run_git(["commit", "-m", message], root)

    return [git_status, git_diff, git_create_branch, git_commit]


def _shell_tools(policy: str, root: Path) -> list[Callable[..., Any]]:
    def run_tests(args: str = "") -> str:
        """Run the repository test suite (python -m pytest [args])."""
        import sys

        argv = [sys.executable, "-m", "pytest", "-q"]
        if args:
            argv.extend(args.split())
        result = subprocess.run(  # noqa: S603
            argv, cwd=root, capture_output=True, text=True, timeout=600
        )
        return ((result.stdout or "") + (result.stderr or ""))[-8000:]

    def run_command(command: str) -> str:
        """Run a non-destructive shell command in the repository root."""
        if _DENIED_SHELL_PATTERNS.search(command):
            raise ToolApprovalDenied(
                f"Command matches the destructive deny-list: {command!r}"
            )
        _guard_mutation(policy, f"run_command({command!r})")
        result = subprocess.run(  # noqa: S602 — policy- and pattern-gated
            command,
            shell=True,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=300,
        )
        return ((result.stdout or "") + (result.stderr or ""))[-8000:]

    return [run_tests, run_command]


def _vault_tools(_policy: str, root: Path) -> list[Callable[..., Any]]:
    vault_root = root / "local-delegation-framework"

    def vault_search(query: str, max_results: int = 20) -> str:
        """Search vault/plan notes for a literal string; returns note:line hits."""
        hits: list[str] = []
        for path in sorted(vault_root.rglob("*.md")):
            try:
                for lineno, line in enumerate(
                    path.read_text(encoding="utf-8").splitlines(), start=1
                ):
                    if query.lower() in line.lower():
                        rel = path.relative_to(vault_root)
                        hits.append(f"{rel}:{lineno}: {line.strip()[:160]}")
                        if len(hits) >= max_results:
                            return "\n".join(hits)
            except (OSError, UnicodeDecodeError):
                continue
        return "\n".join(hits) or "(no matches)"

    def vault_read(note_path: str) -> str:
        """Read a note by path relative to local-delegation-framework/."""
        candidate = (vault_root / note_path).resolve()
        if not candidate.is_relative_to(vault_root):
            raise ToolApprovalDenied(f"Path escapes the vault: {note_path}")
        if candidate.suffix != ".md":
            candidate = candidate.with_suffix(".md")
        return candidate.read_text(encoding="utf-8")

    return [vault_search, vault_read]


_BUCKET_FACTORIES: dict[str, Callable[[str, Path], list[Callable[..., Any]]]] = {
    "files": _files_tools,
    "git": _git_tools,
    "shell": _shell_tools,
    "vault": _vault_tools,
}


# ---------------------------------------------------------------------------
# MCP members
# ---------------------------------------------------------------------------


def _mcp_tool(name: str, url: str, *, headers_env: str | None = None) -> Any:
    """Build an MCPStreamableHTTPTool (lazy import keeps tests offline-safe)."""
    from agent_framework import MCPStreamableHTTPTool

    kwargs: dict[str, Any] = {
        "name": name,
        "url": url,
        # Docs lookups are read-only; never stall an unattended run on them.
        "approval_mode": "never_require",
    }
    if headers_env and os.environ.get(headers_env):
        token = os.environ[headers_env]

        async def header_provider() -> dict[str, str]:
            return {"Authorization": f"Bearer {token}"}

        kwargs["header_provider"] = header_provider
    return MCPStreamableHTTPTool(**kwargs)


def _mandatory_validation_tools(config: Mapping[str, Any]) -> list[Any]:
    """Learn MCP + Context7 — required members of every toolset (WS0/WS3)."""
    overrides = config.get("validation_mcp") or {}
    learn_url = str(overrides.get("learn_url", LEARN_MCP_URL))
    context7_url = str(overrides.get("context7_url", CONTEXT7_MCP_URL))
    return [
        _mcp_tool("microsoft-learn", learn_url),
        _mcp_tool("context7", context7_url, headers_env="CONTEXT7_API_KEY"),
    ]


# ---------------------------------------------------------------------------
# Public registry API
# ---------------------------------------------------------------------------


def get_toolset_config(config: Mapping[str, Any], toolset_name: str) -> dict[str, Any]:
    toolsets = config.get("toolsets")
    if not isinstance(toolsets, Mapping) or toolset_name not in toolsets:
        raise KeyError(f"Unknown toolset: {toolset_name}")
    toolset = toolsets[toolset_name]
    if not isinstance(toolset, Mapping):
        raise ValueError(f"Toolset config must be a mapping: {toolset_name}")
    policy = str(toolset.get("approval_policy", "deny"))
    if policy not in _POLICIES:
        raise ValueError(
            f"Toolset '{toolset_name}' has invalid approval_policy '{policy}' "
            f"(expected one of {_POLICIES})"
        )
    if str(toolset.get("type", "")) == "foundry_toolbox":
        raise NotImplementedError(
            "foundry_toolbox toolsets are reserved for the future Foundry hop "
            "(see harness-improvements WS3); not yet supported"
        )
    return dict(toolset)


def resolve_toolset(
    config: Mapping[str, Any],
    toolset_name: str,
    *,
    include_mcp: bool = True,
) -> list[Any]:
    """Resolve a named toolset into a list of tools for an agent identity.

    ``include_mcp=False`` skips remote MCP members (mandatory validation MCPs
    included) — used by offline tests; production callers keep the default.
    """
    toolset = get_toolset_config(config, toolset_name)
    policy = str(toolset.get("approval_policy", "deny"))
    root = _repo_root()

    tools: list[Any] = []
    if include_mcp:
        tools.extend(_mandatory_validation_tools(config))

    for bucket in toolset.get("buckets", []) or []:
        bucket = str(bucket)
        if bucket not in KNOWN_BUCKETS:
            logger.warning(
                "Toolset '%s' names unknown bucket '%s'; skipping", toolset_name, bucket
            )
            continue
        if bucket in _UNIMPLEMENTED_BUCKETS:
            logger.info(
                "Toolset '%s' bucket '%s' skipped: %s",
                toolset_name,
                bucket,
                _UNIMPLEMENTED_BUCKETS[bucket],
            )
            continue
        tools.extend(_BUCKET_FACTORIES[bucket](policy, root))

    if include_mcp:
        for server in toolset.get("mcp_servers", []) or []:
            if not isinstance(server, Mapping) or not server.get("enabled", True):
                continue
            tools.append(_mcp_tool(str(server["name"]), str(server["url"])))

    return tools


def resolve_agent_tools(
    config: Mapping[str, Any],
    agent_config: Mapping[str, Any],
    *,
    include_mcp: bool = True,
) -> list[Any]:
    """Resolve the toolset referenced by an agent config (or [] if none)."""
    toolset_name = agent_config.get("toolset")
    if not toolset_name:
        return []
    return resolve_toolset(config, str(toolset_name), include_mcp=include_mcp)
