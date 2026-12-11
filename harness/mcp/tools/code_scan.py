"""scan: read a script before it runs (nothing is run) and check it against the groups it declared. It finds the groups the
script imports from hx and the calls it makes through them, so a mistake is answered with its cause and a fix before the
sandbox starts. A call the reading cannot see (a function kept in a variable) is not missed: every call is judged again
as it is made."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Optional

from harness.mcp.tools.code_hx import Fn
from harness.utils.contracts import READ, WRITE


@dataclass(frozen=True)
class Call:
    """A call of hx.<group>.<name>(...) at a line of the script."""
    group: str
    name: str
    line: int


@dataclass(frozen=True)
class Seen:
    """What reading a script showed: the groups it imports from hx and the calls it makes through them."""
    groups: set[str] = field(default_factory=set)
    calls: list[Call] = field(default_factory=list)


@dataclass(frozen=True)
class Problem:
    """Why a script may not run: a cause of the envelope's table and the fields its sentences name."""
    cause: str
    fields: dict[str, str]


def calls_of(code: str) -> Seen:
    """The groups imported from hx and the calls made through them or through `hx.<group>`.

    Args:
        code: the script; one that does not parse shows nothing (the sandbox reports the syntax error).

    Returns:
        What it showed, calls in the order of the script.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return Seen()
    alias: dict[str, str] = {}  # a name of the script -> the group it stands for
    whole: set[str] = set()  # names that stand for hx itself
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "hx":
            alias.update({a.asname or a.name: a.name for a in node.names})
        elif isinstance(node, ast.Import):
            whole.update(a.asname or a.name for a in node.names if a.name == "hx")
    calls = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        owner = node.func.value
        if isinstance(owner, ast.Name) and owner.id in alias:
            calls.append(Call(alias[owner.id], node.func.attr, node.lineno))
        elif isinstance(owner, ast.Attribute) and isinstance(owner.value, ast.Name) and owner.value.id in whole:
            calls.append(Call(owner.attr, node.func.attr, node.lineno))
    return Seen(set(alias.values()), sorted(calls, key=lambda c: (c.line, c.group, c.name)))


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
