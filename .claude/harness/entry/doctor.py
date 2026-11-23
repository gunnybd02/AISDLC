"""The health of the harness: every problem of the tree as an ERROR line, then the count. Exit 1 when there is one,
2 when the harness does not even load."""
from __future__ import annotations

import os
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent.parent  # the code this entry belongs to (a release, or the work tree)
BESIDE = CODE_DIR / ".claude"  # harness/ at the repository root: the home is the .claude folder in it
CLAUDE_DIR = Path(os.environ.get("HARNESS_HOME") or (BESIDE if BESIDE.is_dir() else CODE_DIR))  # the home (anchor.py)


def main() -> int:
    """Print every problem of the tree as an ERROR line, then the count.

    Returns:
        The exit code: 0 no problem, 1 problems, 2 when the harness does not load.
    """
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.path.insert(0, str(CODE_DIR))
        from harness.assemble.engine.checks import doctor, report
        problems = doctor(CLAUDE_DIR)
    except BaseException as e:
        print(f"ERROR the harness does not load: {type(e).__name__}: {e}")
        return 2
    print(report(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
