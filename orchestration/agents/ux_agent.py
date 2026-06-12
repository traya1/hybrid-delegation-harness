"""UX/UI agent — components, styling, layout, accessibility."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from agent_framework.ollama import OllamaChatClient


async def create_ux_agent(
    agent_config: Mapping[str, Any],
    tools: list[Any] | None = None,
) -> object:
    """Create a UX agent backed by a local Ollama model.

    ``tools`` is the resolved toolset for this identity (WS3 registry).
    """
    model = str(agent_config["model"])
    prompt_path = Path(str(agent_config["system_prompt_path"]))
    instructions = prompt_path.read_text(encoding="utf-8")

    client = OllamaChatClient(model=model)
    return client.as_agent(
        name="ux",
        instructions=instructions,
        tools=tools or None,
    )