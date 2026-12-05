"""The code layer: what a clone's code says about itself, computed at each call and never written by hand (the
semantic layer, why and ac, is people's: utils/context/semantic.py).

- graph: each Python file and the files it imports (absolute and relative imports, at any depth, resolved to a module
  file or a package's __init__.py; a src/ folder counts as a root too);
- importers: the files that import a file directly;
- impacted_tests: the test modules a change of some files reaches: those that import them directly or through other
  files, those named after them, and those the fast runner's map saw read them (utils/plan/fast.py, kept where
  utils/plan/verify.map_path says). A non-Python file reaches only the last two."""
from __future__ import annotations

import ast
import json
import os
from collections import deque
from pathlib import Path
from typing import Any

from harness.utils.context.sketch import SKIP, STEM
from harness.utils.plan.files import is_test
from harness.utils.plan.verify import map_path

ROOTS = ("", "src/")  # where top packages sit


def python_files(clone: Path) -> list[str]:
    """Every .py file of the clone (paths from it), skipped and hidden folders left out."""
    out = []
    for top, dirs, names in os.walk(clone):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        out += [(Path(top) / n).relative_to(clone).as_posix() for n in sorted(names) if n.endswith(".py")]
    return out


def module_names(rel: str) -> list[str]:
    """The dotted names a file is imported by (one per root it sits under): a/b/c.py is a.b.c, a/b/__init__.py a.b."""
    out = []
    for root in ROOTS:
        if rel.startswith(root):
            parts = rel[len(root):][:-3].split("/")
            out.append(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
    return [n for n in out if n]


def package_of(rel: str) -> list[str]:
    """The package parts a relative import starts from: a file's folder, a package's own for its __init__.py."""
    parts = rel[:-3].split("/")
    return parts[:-1]


def targets(tree: ast.AST, rel: str) -> list[str]:
    """The dotted names a file's imports name, the most specific first for each (a.b.c before a.b)."""
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                pkg = package_of(rel)[:len(package_of(rel)) - node.level + 1]
                base = ".".join(pkg + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            out += [f"{base}.{a.name}" if base else a.name for a in node.names] + [base]
    return [t for t in out if t]


def graph(clone: str | Path) -> dict[str, set[str]]:
    """Each Python file of the clone and the clone's files it imports."""
    clone = Path(clone)
    files = python_files(clone)
    by_name = {name: rel for rel in files for name in module_names(rel)}
    out: dict[str, set[str]] = {}
    for rel in files:
        try:
            tree = ast.parse((clone / rel).read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError):
            out[rel] = set()
            continue
        deps, named = set(), targets(tree, rel)
        for name in named:
            if name in by_name and not any(n.startswith(name + ".") and n in by_name for n in named):
                deps.add(by_name[name])  # the module itself, not its package, when both are named
        out[rel] = deps - {rel}
    return out


def importers(g: dict[str, set[str]], path: str) -> list[str]:
    """The files that import path directly."""
    return sorted(f for f, deps in g.items() if path in deps)


def reach(g: dict[str, set[str]], paths: list[str]) -> set[str]:
    """The files that import any of paths directly or through others, with paths themselves."""
    back: dict[str, set[str]] = {}
    for f, deps in g.items():
        for d in deps:
            back.setdefault(d, set()).add(f)
    seen, todo = set(paths), deque(paths)
    while todo:
        for f in back.get(todo.popleft(), ()):
            if f not in seen:
                seen.add(f)
                todo.append(f)
    return seen


def fast_reads(clone: str | Path) -> dict[str, Any]:
    """The fast runner's map of the clone, {test module: {reads, process}}; {} when there is none. The runner writes
    the modules under the key modules ({"modules": {...}}); a map written flat reads as it is."""
    try:
        data = json.loads(Path(map_path(clone)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data["modules"] if isinstance(data.get("modules"), dict) else data


def impacted_tests(clone: str | Path, g: dict[str, set[str]], paths: list[str]) -> list[str]:
    """The test files a change of paths reaches: through imports, by name, and by the fast map's reads.

    Args:
        clone: the clone.
        g: its graph.
        paths: the changed files, from the clone.

    Returns:
        Test file paths, sorted.
    """
    found = {f for f in reach(g, list(paths)) if is_test(f)}
    stems = {Path(p).stem for p in paths}
    found |= {f for f in g if is_test(f) and STEM.sub("", Path(f).stem) in stems}
    changed = set(paths)
    for module, seen in fast_reads(clone).items():
        if isinstance(seen, dict) and changed & set(seen.get("reads") or []):
            found.add(module.replace(".", "/") + ".py")
    return sorted(found)
