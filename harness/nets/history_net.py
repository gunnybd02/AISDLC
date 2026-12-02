"""history: the history of a change lives in its pull request (lookback.built reads it back), not in the code. A note of
a plan's number in the source (harness/ with its nets, tests left out) may not grow: the count stays at or under
BUDGET, and BUDGET is lowered as the notes left inside sentences are reworded, never raised."""
from __future__ import annotations

import re
from pathlib import Path

from harness.nets import files, read

BUDGET = 81  # the notes left after the cleanup of the simple tags; lower it as more go, never raise it
NOTE = re.compile(r"\b[Pp]lans? \d+")


def count(claude_dir: Path) -> int:
    """How many plan-number notes the source holds.

    Args:
        claude_dir: the tree read.

    Returns:
        The count over every .py file of harness/ and its nets.
    """
    return sum(len(NOTE.findall(read(path))) for _, path in files(claude_dir, (".py",), ("harness", "harness/nets")))


def check(claude_dir: Path) -> list[str]:
    """One line when the source holds more plan-number notes than the budget.

    Args:
        claude_dir: the tree read.

    Returns:
        "history: ..." or nothing.
    """
    found = count(claude_dir)
    if found <= BUDGET:
        return []
    return [f"history: the source holds {found} notes of a plan's number, at most {BUDGET}: write the history in the "
            "pull request's What changed part (lookback.built reads it back), not in the code"]
