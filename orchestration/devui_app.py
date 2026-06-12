# orchestration/devui_app.py
import argparse
import asyncio
import os

from agent_framework.devui import serve
from dotenv import load_dotenv

from orchestration.agent_registry import build_agent
from orchestration.config import load_config
from orchestration.observability import configure_observability

DEVUI_ROLES = ("dev", "ux")  # review is a workflow HITL gate (ADR-002), not an agent role


async def _build_entities(config: dict) -> list:
    """Build agents in a short-lived loop. Factories do no real awaiting, so this is safe."""
    return [await build_agent(config, role) for role in DEVUI_ROLES]


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch DevUI for local agents.")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="127.0.0.1")   # localhost per MS guidance
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    # .env is not auto-loaded by Agent Framework; OTLP endpoint may live there.
    load_dotenv()
    configure_observability(default_service_name="devui")

    # DevUI is the one surface where 'interactive' approval policies apply.
    os.environ.setdefault("ORCHESTRATOR_MODE", "devui")

    config = load_config()
    
    # Build agents before handing to serve()'s loop
    entities = asyncio.run(_build_entities(config))

    # agent-framework-devui >= 1.0.0b260528 settled on instrumentation_enabled
    # (the earlier tracing_enabled shim is gone with the WS2-A upgrade).
    serve(
        entities=entities,
        host=args.host,
        port=args.port,
        auto_open=not args.no_open,
        instrumentation_enabled=True,
    )


if __name__ == "__main__":
    main()
