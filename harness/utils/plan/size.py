"""Step size: a step is one concern. A step whose files hold more than SIZE code files gets a note in the plan's answer
(plan_present and plan_revise), so the model and the user see it before the form. It is a note, never a refusal: a
move of one function to its owner can touch many files and still be one concern. Tests and files that are not code
(.md, .json...) are not counted: utils/plan/stop.is_code and utils/plan/files.is_test own those two words."""
from __future__ import annotations

from typing import Any

from harness.utils.plan.files import is_test
from harness.utils.plan.stop import is_code

SIZE = 8  # code files per step; a starting number, kept in this one place


def code_files(step: dict[str, Any]) -> list[str]:
    """The code files a step changes: its files that are code and not tests."""
    return [str(f) for f in step.get("files") or [] if is_code(str(f)) and not is_test(str(f))]


def notes(items: dict[str, Any]) -> list[str]:
    """One note per step of the plan over SIZE code files.

    Args:
        items: the plan's items (steps, each with files).

    Returns:
        "Size: step <n> (<commit>) changes <k> code files, ..." per such step; [] for none or a plan with no steps.
    """
    out = []
    for n, step in enumerate(items.get("steps") or [], 1):
        found = len(code_files(step))
        if found > SIZE:
            out.append(f"Size: step {n} ({step.get('commit') or 'no commit line'}) changes {found} code files, more than "
                       f"{SIZE}: a step is one concern; split it if it holds more than one (a note, never a refusal).")
    return out
