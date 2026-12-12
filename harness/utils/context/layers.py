"""The two layers as lines, with one owner: the semantic layer of a feature (does, why, ac, call: semantic.py) and the
code layer of files (importers, the tests a change reaches: codemap.py). The context actions, a child's brief (spawn)
and the parent's check of a child all say them this way."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from harness.utils.context import codemap, semantic
from harness.utils.plan.files import is_test

SHOWN = 12  # the most paths a list line names
BEFORE_HANDBACK = ("Before your handback: context_read.impact() on your branch. It names the tests your change "
                   "reaches and the rules (ac) of the features it touches: run those tests with verify, and keep "
                   "those rules. The orchestrator's check runs the same tests again.")


def before_handback(path: str = "") -> str:
    """The closing line of a brief: the impact call to run before the handback, with the context folder when one is
    given (a lane's own clone has no folder of its own to find), else the call with no path (a child's)."""
    if not path:
        return BEFORE_HANDBACK
    return BEFORE_HANDBACK.replace("impact()", "impact(path=" + json.dumps(path, ensure_ascii=False) + ")", 1)


def some(paths: list[str]) -> str:
    """The paths joined, at most SHOWN of them, with how many more."""
    more = f" (+{len(paths) - SHOWN} more)" if len(paths) > SHOWN else ""
    return (", ".join(paths[:SHOWN]) or "none") + more


def verify_line(clone: str, tests: list[str]) -> str:
    """The one verify call that runs only these test files, through the harness's door."""
    anchor = Path(clone) / "anchor.py"
    door = str(anchor) if anchor.is_file() else "<core>/anchor.py"
    modules = " ".join(t[:-3].replace("/", ".") for t in tests if t.endswith(".py"))
    return f"python3 {door} cli verify -- python3 -m unittest {modules}"


def code_lines(clone: str, files: list[str], g: Optional[dict[str, set[str]]] = None, run: bool = True) -> list[str]:
    """The code layer of files: their importers, the tests a change of them reaches, and (run) the verify line for
    those."""
    g = codemap.graph(clone) if g is None else g
    users = sorted({u for f in files for u in codemap.importers(g, f)} - set(files))
    tests = codemap.impacted_tests(clone, g, files)
    total = sum(1 for f in g if is_test(f) and Path(f).name.startswith("test_"))
    out = [f"Imported by ({len(users)}): {some(users)}",
           f"Tests a change reaches ({len(tests)} of {total} test modules): {some(tests)}"]
    if tests and run:
        out.append(f"Run only these: {verify_line(clone, tests)}")
    return out


def meaning(name: str, entry: dict[str, Any]) -> list[str]:
    """The semantic layer of one feature: does, why, ac and call."""
    out = [f"{name}: {entry.get('does') or '(no does line)'}",
           f"  why: {entry.get('why') or '(not written yet: add why to the map)'}"]
    rules = semantic.listed(entry.get("ac"))
    out += [f"  ac: {r}" for r in rules] or ["  ac: (none written yet: add the rules it keeps to the map)"]
    return out + ([f"  call: {entry['call']}"] if entry.get("call") else [])


def full_name(rmap: dict[str, Any], entry: dict[str, Any]) -> str:
    """The module.feature name of an entry of the map."""
    return next(n for n, e in semantic.entries(rmap) if e is entry)


def brief_lines(path: str, url: str, clone: str, names: list[str], impact_path: str = "") -> list[str]:
    """The features part of a child's brief: each named feature's meaning and code layer, then what to run before the
    handback; [] for a card that names none.

    Args:
        path: the context folder ("" for the HARNESS_CONTEXT setting).
        url: the unit's repository URL.
        clone: the parent's clone of it ("" for none: no code layer).
        names: the card's features.
        impact_path: the context folder the closing impact call names ("" for the call with no path).

    Returns:
        The lines; an unknown name, or no map, is said and the child works from its card's paths.
    """
    if not names:
        return []
    try:
        rmap = semantic.repo_map(path, url)
    except semantic.ContextError as e:
        return [f"Your features ({', '.join(names)}): no map at the orchestrator ({e}); work from your card's paths.",
                before_handback(impact_path)]
    g = codemap.graph(clone) if clone else None
    out = ["Your features: what each is for, the rules it keeps and what a change of it reaches (from the "
           "orchestrator's map and code: no search needed)."]
    for name in names:
        entry = semantic.feature(rmap, name)
        if entry is None:
            out.append(f"{name}: not in the map of {rmap['name']}; work from your card's paths.")
            continue
        code = semantic.listed(entry.get("code"))
        out += meaning(full_name(rmap, entry), entry) + [f"  code: {some(code)}",
                                                         f"  tests: {some(semantic.listed(entry.get('tests')))}"]
        if g is not None:
            out += [f"  {line}" for line in code_lines(clone, code, g, run=False)]
    return out + [before_handback(impact_path)]


def check_impact(path: str, url: str, root: str, files: list[str]) -> tuple[list[str], list[str]]:
    """What a child's change reaches, for the parent's check.

    Args:
        path: the context folder ("" for the HARNESS_CONTEXT setting).
        url: the unit's repository URL.
        root: the unit's folder in the check's checkout.
        files: the files the child's own commits changed, from root.

    Returns:
        (the test files the change reaches, from root; the lines: those tests, then the features touched with their
        ac, or why no map was read).
    """
    g = codemap.graph(root)
    tests = codemap.impacted_tests(root, g, files)
    lines = [f"tests the change reaches, run again with its AC tests ({len(tests)}): {some(tests)}"]
    try:
        rmap = semantic.repo_map(path, url)
    except semantic.ContextError as e:
        return tests, lines + [f"features it touched: no map ({e})"]
    touched = semantic.features_of(rmap, files)
    lines.append(f"features it touched ({len(touched)}): {', '.join(n for n, _ in touched) or 'none in the map'}")
    for name, entry in touched:
        lines += [f"  {name} ac: {r}" for r in semantic.listed(entry.get("ac"))]
    return tests, lines
