"""layers: inside utils, imports point down. Each sub-package of harness/utils sits in one layer of ORDER, lowest
first, and the files right in utils/ (contracts, shapes...) are the bottom: a file imports its own package and lower
layers, never a higher one. Imports inside a function count too. The upward imports left from before the rule stay
exactly at BUDGET, which is lowered as each one is untangled (its function moved to the lower package that owns it),
never raised. A package in no layer is reported: a new package takes its place in ORDER."""
from __future__ import annotations

import ast
from pathlib import Path

from harness.nets import files, nodes, parse, read

ORDER = ({"", "secret"}, {"shell", "gateway", "git", "maint"}, {"ledger"}, {"forge"}, {"plan"}, {"sessions"},
         {"orchestra"}, {"report", "context"})  # "" is the files right in utils/; report and context read the rest
BUDGET = 24  # the upward imports left; lower it with each untangle, never raise it
UTILS = "harness/utils"


def package(rel: str) -> str:
    """The utils package of a file: the folder under harness/utils, or "" for a file right in it."""
    parts = rel.split("/")[2:]
    return parts[0] if len(parts) > 1 else ""


def layer(name: str) -> int | None:
    """The layer of a utils package (0 is the lowest); None for a package in no layer."""
    return next((i for i, names in enumerate(ORDER) if name in names), None)


def targets(tree: ast.AST) -> list[str]:
    """The utils modules a file's import statements name, one per statement (`from harness.utils import a, b` names
    each), at any depth."""
    out: list[str] = []
    for node in nodes(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == "harness.utils":
                out += [f"harness.utils.{alias.name}" for alias in node.names]
            elif node.module.startswith("harness.utils."):
                out.append(node.module)
        elif isinstance(node, ast.Import):
            out += [alias.name for alias in node.names if alias.name.startswith("harness.utils.")]
    return out


def upward(claude_dir: str | Path) -> tuple[list[str], list[str]]:
    """The imports that point up inside utils, and the packages in no layer.

    Args:
        claude_dir: the tree read.

    Returns:
        (["<file> -> <module>", ...], [package, ...]); a file that does not parse is left to the imports net.
    """
    found = list(files(claude_dir, (".py",), (UTILS,)))
    packages = {package(rel) for rel, _ in found}
    up: list[str] = []
    for rel, path in found:
        own = layer(package(rel))
        if own is None:
            continue
        try:
            tree = parse(read(path))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for module in targets(tree):
            name = module.split(".")[2]
            other = layer(name if name in packages else "")
            if other is not None and other > own:
                up.append(f"{rel} -> {module}")
    return up, sorted(p for p in packages if layer(p) is None)


def check(claude_dir: Path) -> list[str]:
    """A line per package in no layer, and one when the upward imports are not exactly the budget.

    Args:
        claude_dir: the tree read.

    Returns:
        "layers: ..." lines, or nothing.
    """
    up, unplaced = upward(claude_dir)
    out = [f"layers: harness/utils/{name} is in no layer: give it its place in ORDER in harness/nets/layers_net.py"
           for name in unplaced]
    order = " < ".join("/".join(sorted(n or "(top files)" for n in names)) for names in ORDER)
    if len(up) > BUDGET:
        out.append(f"layers: {len(up)} imports point up inside utils, at most {BUDGET} ({order}): move the function to "
                   f"the lower package that owns it. Upward now: {'; '.join(up)}")
    elif len(up) < BUDGET:
        out.append(f"layers: {len(up)} imports point up inside utils, the budget is {BUDGET}: lower BUDGET to "
                   f"{len(up)} in harness/nets/layers_net.py (it only goes down)")
    return out
