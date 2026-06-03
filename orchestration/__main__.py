"""CLI entry point for the orchestrator.

Usage:
    python -m orchestration --plan-id <plan-id>
"""

import argparse
import asyncio
import sys

from orchestration.config import load_config
from orchestration.orchestrator import run


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the orchestrator against a named plan."
    )
    parser.add_argument(
        "--plan-id",
        required=True,
        help="The plan directory name under plans_dir (e.g. my-plan-001).",
    )
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="Disable streaming output; use blocking mode with heartbeat.",
    )
    parser.add_argument(
        "--show-reasoning",
        action="store_true",
        help="Print agent reasoning content (requires a thinking-capable model).",
    )
    parser.add_argument(
        "--heartbeat-seconds",
        type=float,
        default=15.0,
        metavar="N",
        help="Seconds between heartbeat lines in blocking mode (default: 15).",
    )
    args = parser.parse_args()

    if args.heartbeat_seconds <= 0:
        parser.error("--heartbeat-seconds must be greater than zero")

    try:
        asyncio.run(
            run(
                load_config(),
                plan_id=args.plan_id,
                stream=not args.no_stream,
                show_reasoning=args.show_reasoning,
                heartbeat_seconds=args.heartbeat_seconds,
            )
        )
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
