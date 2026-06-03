"""Helpers for loading and accessing orchestration config."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import yaml


def load_config(path: str | Path = "config.yaml") -> dict[str, Any]:
    """Load YAML config and normalize runtime file paths."""
    config_path = Path(path).expanduser().resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    try:
        with config_path.open("r", encoding="utf-8") as handle:
            raw_config = yaml.safe_load(handle)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in config file: {config_path}") from exc

    if not isinstance(raw_config, dict):
        raise ValueError(f"Config file must contain a mapping: {config_path}")

    config = dict(raw_config)
    config_dir = config_path.parent

    orchestration = _require_mapping(config, "orchestration")
    for key in ("vault_path", "plans_dir"):
        if key in orchestration and isinstance(orchestration[key], str):
            orchestration[key] = _resolve_path(config_dir, orchestration[key])

    agents = _require_mapping(config, "agents")
    for settings in agents.values():
        if isinstance(settings, dict):
            prompt_path = settings.get("system_prompt_path")
            if isinstance(prompt_path, str):
                settings["system_prompt_path"] = _resolve_path(config_dir, prompt_path)

    return config


def get_orchestration_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Return the orchestration config subsection."""
    return _require_mapping(config, "orchestration")


def get_agent_config(config: Mapping[str, Any], agent_name: str) -> dict[str, Any]:
    """Return the config subsection for a named agent."""
    agents = _require_mapping(config, "agents")
    if agent_name not in agents:
        raise KeyError(f"Unknown agent config: {agent_name}")

    agent_config = agents[agent_name]
    if not isinstance(agent_config, dict):
        raise ValueError(f"Agent config must be a mapping: {agent_name}")
    return agent_config


def _require_mapping(config: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = config.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"Config section must be a mapping: {key}")
    return value


def _resolve_path(config_dir: Path, raw_value: str) -> str:
    path = Path(raw_value)
    if not path.is_absolute():
        path = config_dir / path
    return str(path.resolve())
