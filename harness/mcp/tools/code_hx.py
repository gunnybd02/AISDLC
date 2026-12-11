"""hx: the library a script of the code tool imports, built from the action table and never written by hand. One group
per block and effect (<block>_read, <block>_write), so a script declares what it may reach: a function of a write group
is a write. An action a watcher of the harness depends on stays with run (RUN_ONLY, each with its reason). search shows
a function's signature, effect and a call to copy, so the model carries no list."""
from __future__ import annotations

from dataclasses import dataclass

from harness.mcp.actions.table import ActionTable, fields, signature
from harness.mcp.tools.find import words
from harness.utils.contracts import READ, WRITE

FORM = "its answer ends with a form the model must ask, which the hook reads on the run call"
RUN_ONLY: dict[str, str] = {  # "block.name" or "block.*" -> why the action stays with run
    "orchestra.*": "the hook reads its answer to bind, open or watch a lane or a child session",
    "sessions.*": "the hook reads its answer to follow the platform's sessions",
    "secret.*": "the hook keeps the keys it loads out of every answer",
    "plan.plan_present": FORM,
    "plan.plan_revise": FORM,
    "plan.plan_close": FORM,
    "plan.takeover": FORM,
    "plan.merge": "a watcher uses the pass of a merge on the run call",
    "git.mr_open": FORM,
}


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


def reason_of(block: str, name: str) -> str:
    """Why the action stays with run, or "" when a script may call it."""
    return RUN_ONLY.get(f"{block}.{name}") or RUN_ONLY.get(f"{block}.*") or ""


def library(table: ActionTable) -> dict[str, dict[str, Fn]]:
    """The groups of a script: every action of the table that is not run-only.

    Args:
        table: the action table.

    Returns:
        {group: {function name: Fn}}, groups and names sorted.
    """
    groups: dict[str, dict[str, Fn]] = {}
    for block in table.blocks:
        for action in table.actions(block):
            if reason_of(block, action.name):
                continue
            group = group_of(block, action.effect)
            required = tuple(n for n, _, req in fields(action) if req)
            groups.setdefault(group, {})[action.name] = Fn(group, block, action.name, action.effect, signature(action),
                                                           action.summary, required)
    return {g: dict(sorted(groups[g].items())) for g in sorted(groups)}


def left_out(table: ActionTable) -> dict[str, str]:
    """The actions a script may not call, each with its reason.

    Args:
        table: the action table.

    Returns:
        {"block.name": reason} for every action that stays with run.
    """
    return {f"{b}.{a.name}": reason_of(b, a.name) for b in table.blocks for a in table.actions(b) if reason_of(b, a.name)}


def example(fn: Fn) -> str:
    """A call of the function to copy: its import and a print of its call with the required arguments."""
    args = ", ".join(f"{n}=..." for n in fn.required)
    return f"from hx import {fn.group}; print({fn.group}.{fn.name}({args}))"


NOTHING = "Nothing fits these words; try others (a verb or the name of a block)."


def describe(lib: dict[str, dict[str, Fn]], out: dict[str, str], block: str) -> str:
    """The functions of one block, as a script calls them.

    Args:
        lib: the groups of library().
        out: left_out(): the run-only actions.
        block: the block's name.

    Returns:
        One line per function (group, signature, effect, summary) and one per run-only action with its reason; for an
        unknown block, a line naming the known blocks.
    """
    rows = sorted((fn for g in lib.values() for fn in g.values() if fn.block == block), key=lambda f: (f.group, f.name))
    stays = {key: why for key, why in out.items() if key.split(".")[0] == block}
    if not rows and not stays:
        known = sorted({fn.block for g in lib.values() for fn in g.values()} | {key.split(".")[0] for key in out})
        return f"No block {block}; blocks: {', '.join(known)}"
    lines = [f"Block {block}: import a group with `from hx import <group>`, then call <group>.<function>(...):"]
    lines += [f"  {fn.group}.{fn.signature}  [{fn.effect}] - {fn.summary}" for fn in rows]
    lines += [f"  {key}  [run only] - {why}" for key, why in sorted(stays.items())]
    return "\n".join(lines)


def search(lib: dict[str, dict[str, Fn]], query: str, out: dict[str, str] | None = None) -> str:
    """The functions that fit the query, or a hint when none does (matches() is the same without the hint)."""
    return matches(lib, query, out) or NOTHING


def matches(lib: dict[str, dict[str, Fn]], query: str, out: dict[str, str] | None = None) -> str:
    """The functions whose group, name or summary hold a word of the query, best first.

    Args:
        lib: the groups of library().
        query: the words to look for.
        out: left_out(): run-only actions are named too when a word fits them.

    Returns:
        One entry per function: its group, signature and effect, its summary, and an example; run-only matches say to
        use run; "" when nothing fits.
    """
    wanted = words(query)
    scored = sorted(((len(wanted & words(f"{fn.group} {fn.name} {fn.summary}")), fn) for g in lib.values() for fn in g.values()),
                    key=lambda s: (-s[0], s[1].group, s[1].name))
    lines = []
    for score, fn in scored:
        if score:
            lines += [f"{fn.group}.{fn.signature}  [{fn.effect}]", f"    {fn.summary}", f"    example: {example(fn)}"]
    for key, why in sorted((out or {}).items()):
        if wanted & words(key.replace("_", " ")):
            lines.append(f"{key}  [run only]: {why}; call it with run(block, action, args)")
    return "\n".join(lines)
