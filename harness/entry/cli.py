"""The harness from a terminal: python3 <core>/anchor.py cli <door> ... (verify, tool find|guide|run, add file, add
test, add drop-file, add retire-test, behaviors add|list|check, live). It only calls assemble; exit 1 on a refusal, 2
when the harness does not load."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

CODE_DIR = Path(__file__).resolve().parent.parent.parent  # the code this entry belongs to (a release, or the work tree)
BESIDE = CODE_DIR / ".claude"  # harness/ at the repository root: the home is the .claude folder in it
CLAUDE_DIR = Path(os.environ.get("HARNESS_HOME") or (BESIDE if BESIDE.is_dir() else CODE_DIR))  # the home (anchor.py)


def main(argv: Optional[list[str]] = None) -> int:
    """Run one CLI door of the harness and print its text.

    Args:
        argv: the command line after cli; None reads sys.argv.

    Returns:
        The exit code: the door's (0 done, 1 refused), or 2 when the harness does not load.
    """
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.path.insert(0, str(CODE_DIR))
        from harness.assemble.engine.cli_wire import run_cli
        code, text = run_cli(sys.argv[1:] if argv is None else argv, CLAUDE_DIR)
    except BaseException as e:
        print(f"ERROR the harness does not load: {type(e).__name__}: {e}")
        return 2
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
