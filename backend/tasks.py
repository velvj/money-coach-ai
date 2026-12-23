"""Project commands: `uv run task <name>`, run from backend/.

Replaces a Makefile, because the owner's laptop is Windows and has no `make`
(owner's choice, 2026-12-23; ARCHITECTURE section 4). CI runs the same commands.
Each task arrives with the feature that needs it.
"""

import argparse
import sys

TASKS = {
    "keys": "Create the Ed25519 key pairs in keys/ (arrives in F2, ADR-0008).",
    "eval": "Run the evals with recorded LLM replies (arrives in F15, PRD BR-V1).",
    "eval-live": "Run the evals live as a LangSmith experiment (arrives in F15, PRD BR-V2).",
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="task", description="Money Coach project commands")
    parser.add_argument("name", choices=sorted(TASKS), help="task to run")
    args = parser.parse_args()
    print(f"'{args.name}' is not built yet: {TASKS[args.name]}", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
