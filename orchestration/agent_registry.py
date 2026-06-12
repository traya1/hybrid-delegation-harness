# orchestration/agent_registry.py
from orchestration.agents.dev_agent import create_dev_agent
from orchestration.agents.ux_agent import create_ux_agent
from orchestration.config import get_agent_config
from orchestration.toolsets import resolve_agent_tools

_AGENT_FACTORIES = {
    "dev": create_dev_agent,
    "ux": create_ux_agent,
}


async def build_agent(config: dict, role: str, *, include_mcp_tools: bool = True):
    """Build an agent for the given role using the shared factory registry.

    Tools come from the identity's configured toolset (WS3 registry); adding
    or removing a tool is a config-only change.  ``include_mcp_tools=False``
    skips remote MCP members for offline scenarios (tests).
    """
    factory = _AGENT_FACTORIES.get(role)
    if not factory:
        raise ValueError(f"Unknown agent role: {role}")
    
    # get_agent_config reads config.yaml + prompt path for the specific role
    agent_config = get_agent_config(config, role)
    tools = resolve_agent_tools(config, agent_config, include_mcp=include_mcp_tools)
    return await factory(agent_config, tools=tools)


def agent_factories():
    """Return the mapping of role to factory for external use or testing."""
    return _AGENT_FACTORIES
