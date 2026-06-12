---
name: obsidian
description: Operate this repository's Obsidian vault through the official Obsidian CLI (1.12.7+) with a curated agent-safe allow-list — search, read, backlinks/links graph queries, frontmatter property operations, tags, outline, base queries, vault-scoped note creation/append, link-aware move/rename, templates, and file history. Encodes the repo's vault link conventions (path-qualified wiki-links, vault root = local-delegation-framework/). HARD PRECONDITION; the Obsidian app must be running — always preflight with `obsidian version` and stop cleanly if it fails. Never use eval, command id=, plugin install/uninstall, permanent delete, or dev:* commands. Use for vault search, backlink analysis, frontmatter edits, or note refactors; NOT for plan/task execution artifacts (the orchestrator owns those).
---

# Obsidian vault operations (official CLI)

Wraps the official Obsidian CLI for agent use against this repo's vault. The vault root is
`local-delegation-framework/` (contains `vault/` notes and `plans/` execution artifacts).

## Hard precondition — ALWAYS run first

```text
obsidian version
```

- Exit code 0 → proceed.
- Non-zero ("The CLI is unable to find Obsidian...") → the app is not running. **Stop and
  report**; do NOT retry repeatedly and do NOT attempt to launch the GUI from an
  unattended/batch context. A human must start Obsidian.
- Windows requires the 1.12.7+ installer (`Obsidian.com` redirector on PATH); restart the
  terminal after first registration.

## Targeting

- Prefix every command with the vault when more than one vault is registered:
  `obsidian vault=local-delegation-framework <command>`.
- `file=<name>` uses Obsidian link resolution (no path/extension needed);
  `path=<path>` is exact from the vault root (e.g. `vault/data-model.md`).
- Add `format=json` whenever output will be parsed (`search`, `backlinks`, `properties`,
  `tags`, `base:query`, `outline format=json`).

## Allowed commands (agent allow-list)

| Purpose | Commands |
| --- | --- |
| Search | `search query=<text> [path=<folder>] [limit=<n>] [format=json]`, `search:context query=<text>` (grep-style `path:line:`) |
| Read | `read file=<name>` / `read path=<path>`, `file`, `files [folder=] [ext=]`, `folder path=`, `folders`, `wordcount`, `outline [format=json]` |
| Link graph | `backlinks file=<name> [counts] [format=json]`, `links file=<name>`, `unresolved [verbose]`, `orphans`, `deadends` |
| Frontmatter | `properties [file=] [format=json]`, `property:read name=<n> file=<f>`, `property:set name=<n> value=<v> [type=text\|list\|number\|checkbox\|date\|datetime] file=<f>`, `property:remove name=<n> file=<f>`, `aliases`, `tags [counts] [format=json]`, `tag name=<t>` |
| Bases | `bases`, `base:views`, `base:query file=<base> [view=] format=json\|csv` |
| Write (vault-scoped) | `create name=<n> [path=] [content=] [template=]`, `append file=<f> content=<text>`, `prepend file=<f> content=<text>` |
| Refactor | `move file=<f> to=<path>`, `rename file=<f> name=<new>` — both auto-update internal links **only if** Settings → "Automatically update internal links" is on; verify before trusting a refactor (`property:read` any note after a test rename, or ask the operator) |
| Templates | `templates`, `template:read name=<t> [resolve]` |
| History | `diff file=<f> [from=<n>] [to=<n>]`, `history file=<f>`, `history:read file=<f> version=<n>` |
| Info | `vault [info=...]`, `vaults`, `recents`, `tasks [todo\|done]` |

Multiline content: use `\n` in `content=` values. Quote values containing spaces.

## DENIED — never invoke these

- `eval` (arbitrary JS in the app), `dev:*` (except `dev:screenshot` when a human asks
  for a screenshot), `devtools`, `command id=` (triggers arbitrary app commands),
  `commands`/`hotkey*` enumeration for execution purposes.
- `delete` in any form — **especially `delete permanent`**. File deletion goes through a
  human.
- `plugin:install`, `plugin:uninstall`, `plugin:enable`, `plugin:disable`,
  `plugins:restrict`, `theme:install`, `theme:uninstall`, `theme:set`,
  `snippet:enable`, `snippet:disable`.
- `sync`, `sync:restore`, `history:restore`, `publish:*`, `workspace:delete`.
- `reload` / `restart`.

If a task appears to require a denied command, stop and explain instead.

## Vault conventions (binding — see AGENTS.md §3)

- Wiki-links must be path-qualified when ambiguous: `[[vault/README]]` not `[[README]]`
  (both `vault/README.md` and `plans/README.md` exist).
- `[[data-model]]` resolves to `vault/data-model.md` — the canonical target; never create
  a competing note with that name.
- Files outside `local-delegation-framework/` (e.g. `orchestration/prompts/dev.md`)
  **cannot** be wiki-linked — use relative markdown links in notes that reference them.
- Reusable reference notes belong in `vault/`; `plans/` is reserved for
  orchestration-generated execution artifacts — never `create` notes under `plans/`
  through this skill (the `create-new-task` workflow owns that tree).
- Before adding a wiki-link, confirm the target exists (`files` or `search`); never
  invent links (`unresolved` should not grow).

## Division of labour

- This skill = chat-agent/operator vault tooling (search, graph, frontmatter, refactors).
- `orchestration/context_resolver.py` remains the in-process resolver for orchestration
  context assembly — do not replace it with CLI calls.
- The toolset `vault` bucket (`vault_search`/`vault_read` in
  `orchestration/toolsets.py`) is the offline fallback for local agents; it does not
  require Obsidian to be running.
