"""doctext: a test pins behaviour, not the wording of a doc. A test function that names a doc or a skill file and
asserts text in it breaks at every edit of that text; their count in harness/tests stays at or under BUDGET, which is
lowered as such tests are rewritten, never raised."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from harness.nets import files, nodes, parse, read

BUDGET = 116  # doc-wording tests today; lower it as they are rewritten, never raise it
DOC = re.compile(r"SKILL\.md|skill_docs|\.md\b|docs/")
ASSERTS = ("assertIn", "assertNotIn")


def wording(func: ast.FunctionDef) -> bool:
    """Whether a test function names a doc or skill file and asserts text in or out of something."""
    names = any(isinstance(n, ast.Constant) and isinstance(n.value, str) and DOC.search(n.value) for n in ast.walk(func))
    asserts = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ASSERTS
                  for n in ast.walk(func))
    return names and asserts


def count(claude_dir: Path) -> int:
    """How many test functions of harness/tests check the wording of a doc or skill."""
    found = 0
    for _, path in files(claude_dir, (".py",), ("harness/tests",)):
        if not path.name.startswith("test_"):
            continue
        try:
            tree = parse(read(path))
        except SyntaxError:
            continue
        found += sum(1 for n in nodes(tree)
                     if isinstance(n, ast.FunctionDef) and n.name.startswith("test") and wording(n))
    return found


def check(claude_dir: Path) -> list[str]:
    """One line when more tests check the wording of a doc than the budget allows."""
    found = count(claude_dir)
    if found < BUDGET:
        return [f"doctext: {found} tests check the wording of a doc or skill, the budget is {BUDGET}: lower BUDGET to "
                f"{found} in harness/nets/doctext_net.py (it only goes down)"]
    if found == BUDGET:
        return []
    return [f"doctext: {found} tests check the wording of a doc or skill, at most {BUDGET}: test what the code does, "
            "or that a doc names an action that exists (the doctor's skill check), not its sentences"]
