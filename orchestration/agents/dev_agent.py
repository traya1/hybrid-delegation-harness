"""Software development agent — backend/frontend code, migrations, tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from agent_framework.ollama import OllamaChatClient


def _load_prompt_instructions(resolved_prompt_path: Path) -> str:
    """Read the prompt file and return its text as the agent's instructions.

    Raises FileNotFoundError with a diagnostic message when the file is
    absent.  The path is expected to be absolute and already resolved by
    orchestration.config.load_config() relative to config.yaml — if this
    raises, check the agents.dev.system_prompt_path entry in config.yaml.
    """
    if not resolved_prompt_path.exists():
        raise FileNotFoundError(
            f"[dev] Prompt file not found: {resolved_prompt_path}\n"
            "Check the agents.dev.system_prompt_path value in config.yaml. "
            "Paths are resolved relative to the config file directory by load_config()."
        )
    return resolved_prompt_path.read_text(encoding="utf-8")


async def create_dev_agent(
    agent_config: Mapping[str, Any],
    tools: list[Any] | None = None,
) -> object:
    """Create a dev agent backed by a local Ollama model.

    ``agent_config`` is the resolved config dict for the ``dev`` role,
    as returned by ``orchestration.config.get_agent_config(config, "dev")``.
    By the time this factory is called, ``system_prompt_path`` is already an
    absolute path — path resolution relative to config.yaml is handled
    upstream by ``orchestration.config.load_config()``.

    ``tools`` is the resolved toolset for this identity (WS3 registry);
    pass-through only — composition is config-driven, not factory-driven.

    The file at ``system_prompt_path`` defines the dev agent's identity.
    To change the agent's behaviour, edit that file or update the path in
    config.yaml.
    """
    model = str(agent_config["model"])
    # Path is already resolved to absolute by load_config(); no further
    # path manipulation is needed here.
    resolved_prompt_path = Path(str(agent_config["system_prompt_path"]))
    instructions = _load_prompt_instructions(resolved_prompt_path)

    client = OllamaChatClient(model=model)
    return client.as_agent(
        name="dev",
        instructions=instructions,
        tools=tools or None,
    )
