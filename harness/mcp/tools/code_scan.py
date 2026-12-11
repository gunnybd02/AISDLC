"""scan: read a script before it runs (nothing is run) and check it against the groups it declared. It finds the groups the
script imports from hx and the calls it makes through them, so a mistake is answered with its cause and a fix before the
sandbox starts. A call the reading cannot see (a function kept in a variable) is not missed: every call is judged again
as it is made."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from harness.mcp.tools.code_hx import Fn
from harness.utils.contracts import READ, WRITE
from harness.utils.scripts import calls_of


@dataclass(frozen=True)
class Problem:
    """Why a script may not run: a cause of the envelope's table and the fields its sentences name."""
    cause: str
    fields: dict[str, str]


def check(code: str, lib: dict[str, dict[str, Fn]], declared: list[str]) -> Optional[Problem]:
    """The first reason the script may not run with these declared groups, or None.

    Args:
        code: the script.
        lib: the groups of code_hx.library().
        declared: the groups the caller declared.

    Returns:
        A Problem: no group declared, a declared group that does not exist, a group the script uses and did not declare,
        a function that does not exist, or a write function called through its read group; None when it fits.
    """
    if not declared:
        return Problem("no-groups", {})
    for group in declared:
        if group not in lib:
            return Problem("unknown-group", {"group": group})
    seen = calls_of(code)
    for group in sorted(seen.groups | {c.group for c in seen.calls}):
        if group not in declared:
            call = next((f"{c.group}.{c.name}" for c in seen.calls if c.group == group), group)
            return Problem("unknown-group" if group not in lib else "undeclared-group", {"group": group, "call": call})
    for call in seen.calls:
        if call.name in lib[call.group]:
            continue
        sibling = call.group[:-len(READ)] + WRITE if call.group.endswith("_" + READ) else ""
        cause = "wrong-group" if call.name in lib.get(sibling, {}) else "unknown-function"
        return Problem(cause, {"call": f"{call.group}.{call.name}"})
    return None
