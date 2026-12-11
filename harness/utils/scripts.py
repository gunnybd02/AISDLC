"""scripts: read a script of the code tool without running it. It finds the groups the script imports from hx and the calls it
makes through them (`from hx import g`, `from hx import g as a`, `import hx` then `hx.g.f(...)`), each with its line and the
keyword arguments whose value is a plain literal. The scan of the tool and the hook read scripts here, so they read them the
same way. A call the reading cannot see (a function kept in a variable) is not found: whoever needs every call judges each as
it is made."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Call:
    """A call of hx.<group>.<name>(...) at a line of the script: its keyword arguments whose value is a literal, and the
    names of those whose value is computed ("*" stands for a positional or ** argument)."""
    group: str
    name: str
    line: int
    args: dict[str, Any] = field(default_factory=dict)
    computed: tuple[str, ...] = ()


@dataclass(frozen=True)
class Seen:
    """What reading a script showed: the groups it imports from hx and the calls it makes through them."""
    groups: set[str] = field(default_factory=set)
    calls: list[Call] = field(default_factory=list)


def arguments_of(node: ast.Call) -> tuple[dict[str, Any], tuple[str, ...]]:
    """The keyword arguments of a call that are literals, and the names of those that are not.

    Args:
        node: the call.

    Returns:
        ({name: value} for each keyword whose value is a literal, the names of the others, "*" once for a positional or
        ** argument).
    """
    given: dict[str, Any] = {}
    computed = ["*"] if node.args or any(k.arg is None for k in node.keywords) else []
    for keyword in node.keywords:
        if keyword.arg is None:
            continue
        try:
            given[keyword.arg] = ast.literal_eval(keyword.value)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            computed.append(keyword.arg)
    return given, tuple(dict.fromkeys(computed))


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
            group = alias[owner.id]
        elif isinstance(owner, ast.Attribute) and isinstance(owner.value, ast.Name) and owner.value.id in whole:
            group = owner.attr
        else:
            continue
        given, computed = arguments_of(node)
        calls.append(Call(group, node.func.attr, node.lineno, given, computed))
    return Seen(set(alias.values()), sorted(calls, key=lambda c: (c.line, c.group, c.name)))
