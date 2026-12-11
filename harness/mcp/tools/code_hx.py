"""hx: the library a script of the code tool imports, built from the action table and never written by hand. One group
per block and effect (<block>_read, <block>_write), so a script declares what it may reach: a function of a write group
is a write. Every action of the table is a function of its group. search shows a function's signature, effect and a call
to copy, so the model carries no list."""
from __future__ import annotations

from dataclasses import dataclass

from harness.mcp.actions.table import ActionTable, fields, signature
from harness.mcp.tools.find import words
from harness.utils.contracts import READ, WRITE

NOTHING = "Nothing fits these words; try others (a verb or the name of a block)."


@dataclass(frozen=True)
class Fn:
    """One function of a group: the action it calls, its effect, how it is called and what it does."""
    group: str
    block: str
    name: str
    effect: str
    signature: str
    summary: str
    required: tuple[str, ...]


def group_of(block: str, effect: str) -> str:
    """The group a block's action of that effect belongs to: <block>_read or <block>_write."""
    return f"{block}_{WRITE if effect == WRITE else READ}"


def library(table: ActionTable) -> dict[str, dict[str, Fn]]:
    """The groups of a script: every action of the table.

    Args:
        table: the action table.

    Returns:
        {group: {function name: Fn}}, groups and names sorted.
    """
    groups: dict[str, dict[str, Fn]] = {}
    for block in table.blocks:
        for action in table.actions(block):
            group = group_of(block, action.effect)
            required = tuple(n for n, _, req in fields(action) if req)
            groups.setdefault(group, {})[action.name] = Fn(group, block, action.name, action.effect, signature(action),
                                                           action.summary, required)
    return {g: dict(sorted(groups[g].items())) for g in sorted(groups)}


def example(fn: Fn) -> str:
    """A call of the function to copy: its import and a print of its call with the required arguments."""
    args = ", ".join(f"{n}=..." for n in fn.required)
    return f"from hx import {fn.group}; print({fn.group}.{fn.name}({args}))"


def describe(lib: dict[str, dict[str, Fn]], block: str) -> str:
    """The functions of one block, as a script calls them.

    Args:
        lib: the groups of library().
        block: the block's name.

    Returns:
        One line per function (group, signature, effect, summary); for an unknown block, a line naming the known blocks.
    """
    rows = sorted((fn for g in lib.values() for fn in g.values() if fn.block == block), key=lambda f: (f.group, f.name))
    if not rows:
        return f"No block {block}; blocks: {', '.join(sorted({fn.block for g in lib.values() for fn in g.values()}))}"
    lines = [f"Block {block}: import a group with `from hx import <group>`, then call <group>.<function>(...):"]
    return "\n".join(lines + [f"  {fn.group}.{fn.signature}  [{fn.effect}] - {fn.summary}" for fn in rows])


def search(lib: dict[str, dict[str, Fn]], query: str) -> str:
    """The functions that fit the query, or a hint when none does (matches() is the same without the hint)."""
    return matches(lib, query) or NOTHING


def matches(lib: dict[str, dict[str, Fn]], query: str) -> str:
    """The functions whose group, name or summary hold a word of the query, best first.

    Args:
        lib: the groups of library().
        query: the words to look for.

    Returns:
        One entry per function: its group, signature and effect, its summary, and an example; "" when nothing fits.
    """
    wanted = words(query)
    scored = sorted(((len(wanted & words(f"{fn.group} {fn.name} {fn.summary}")), fn) for g in lib.values() for fn in g.values()),
                    key=lambda s: (-s[0], s[1].group, s[1].name))
    lines = []
    for score, fn in scored:
        if score:
            lines += [f"{fn.group}.{fn.signature}  [{fn.effect}]", f"    {fn.summary}", f"    example: {example(fn)}"]
    return "\n".join(lines)
