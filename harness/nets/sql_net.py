"""sql: one owner per query. The same SQL text (spaces folded, 20 characters or more) written in two or more source
files is a copy; the count of such texts in harness/ (nets and tests left out) stays at or under BUDGET, which is
lowered as each query gets its owner, never raised."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from harness.nets import files, nodes, parse, read

BUDGET = 15  # SQL texts still copied in 2+ files; lower it as each gets one owner, never raise it
SQL = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE)\b", re.I)
SHORTEST = 20  # shorter texts are pieces of a query built in parts, not a query


def copies(claude_dir: Path) -> dict[str, list[str]]:
    """Each SQL text found in two or more source files, with those files."""
    where: dict[str, set[str]] = {}
    for rel, path in files(claude_dir, (".py",), ("harness",)):
        try:
            tree = parse(read(path))
        except SyntaxError:
            continue
        for node in nodes(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and SQL.match(node.value):
                text = " ".join(node.value.split())
                if len(text) >= SHORTEST:
                    where.setdefault(text, set()).add(str(rel))
    return {text: sorted(found) for text, found in where.items() if len(found) > 1}


def check(claude_dir: Path) -> list[str]:
    """One line when more SQL texts are copied across files than the budget allows."""
    found = copies(claude_dir)
    if len(found) < BUDGET:
        return [f"sql: {len(found)} SQL texts are written in two or more files, the budget is {BUDGET}: lower BUDGET "
                f"to {len(found)} in harness/nets/sql_net.py (it only goes down)"]
    if len(found) == BUDGET:
        return []
    return [f"sql: {len(found)} SQL texts are written in two or more files, at most {BUDGET}: give the query one owner "
            "(a function or a constant beside its table) and call it"]
