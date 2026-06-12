"""Module entry point — delegates to the harness CLI (WS5).

Usage (legacy AppHost contract, still supported):
    python -m orchestration --plan-id <plan-id>

Full subcommand surface (equivalent to the `harness` console script):
    python -m orchestration run --plan-id <plan-id>
    python -m orchestration run --plan-id <plan-id> --task-id <NNN> --verdict pass
    python -m orchestration status | devui | eval | doctor
"""

import sys

from orchestration.cli import main

if __name__ == "__main__":
    sys.exit(main())
