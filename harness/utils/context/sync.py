"""sync: the map follows the code. From the last row of the repository's checkpoints.csv (utils/context/checkpoints.py;
with none, every code file) to the clone's HEAD: a renamed file moves its path in the code and tests of the feature
that holds it; a new code file gets a draft feature in its folder's module; a does line still equal to the old
docstring follows the new one; a behaviour of the repository's registry whose test imports a touched file adds its
what [from id] to the feature's ac (once) and fills an empty why. A touched feature that keeps no ac is named, with the
note call that writes it. The map's own text is never read for meaning: only its paths and these lines change."""
from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

from harness.utils.context import checkpoints, codemap, semantic, sketch
from harness.utils.git.facts import head
from harness.utils.git.github import repo_key
from harness.utils.git.run import GitError, git
from harness.utils.plan.files import is_test
from harness.utils.plan.stop import is_code

REGISTRY = ".claude/project/behaviors.json"


def doc_of(text: str) -> str:
    """The first docstring line of Python source; "" for none or text that does not parse."""
    try:
        doc = (ast.get_docstring(ast.parse(text)) or "").strip()
    except (SyntaxError, ValueError):
        return ""
    return doc.splitlines()[0].strip() if doc else ""


def old_doc(clone: Path, commit: str | None, path: str) -> str:
    """The docstring line a file had at a commit ("" for none, a file of another language or no commit)."""
    if not commit or not path.endswith(".py"):
        return ""
    try:
        return doc_of(str(git(clone, "show", f"{commit}:{path}")))
    except GitError:
        return ""


def changes(clone: Path, since: str | None) -> list[tuple[str, str, str]]:
    """(status, old path, new path) of the files changed from since to HEAD: A, M, D or R; every tracked file as A with
    no since (or one the clone does not know)."""
    try:
        if since:
            git(clone, "cat-file", "-e", f"{since}^{{commit}}")
            lines = str(git(clone, "diff", "--name-status", "-M", since, "HEAD")).splitlines()
            rows = [line.split("\t") for line in lines if line.strip()]
            return [(r[0][0], r[1], r[-1]) for r in rows if len(r) >= 2]
        return [("A", p, p) for p in str(git(clone, "ls-files")).splitlines() if p]
    except GitError:
        return [("A", p, p) for p in str(git(clone, "ls-files")).splitlines() if p]


def entries(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(module.feature, entry) of every feature of a map's data, the entries themselves (to change in place)."""
    return [(f"{m}.{k}", e) for m, mod in (data.get("modules") or {}).items() if isinstance(mod, dict)
            for k, e in (mod.get("features") or {}).items() if isinstance(e, dict)]


def moved(value: Any, old: str, new: str) -> Any:
    """A code or tests entry (one text or a list) with the path old replaced by new."""
    if isinstance(value, list):
        return [new if str(v) == old else v for v in value]
    return new if str(value) == old else value


def register(clone: Path) -> dict[str, dict[str, Any]]:
    """The active behaviours of the clone's registry ({} with none): id -> {what, why, tests}."""
    try:
        data = json.loads((clone / REGISTRY).read_text(encoding="utf-8")).get("behaviors") or {}
    except (OSError, ValueError, AttributeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict) and v.get("status", "active") == "active"}


def add_features(data: dict[str, Any], clone: Path, added: list[str]) -> list[str]:
    """Draft a feature for each new code file the map holds in no feature; returns their names."""
    held = {p for _, e in entries(data) for p in semantic.listed(e.get("code"))}
    tests = sketch.files_of(clone)[1]
    out = []
    for rel in added:
        stem = Path(rel).stem
        if rel in held or not is_code(rel) or is_test(rel) or stem == "__init__":
            continue
        folder = str(Path(rel).parent.as_posix())
        path = f"{folder}/" if folder != "." else "./"
        modules = data.setdefault("modules", {})
        at = next((k for k, m in modules.items() if isinstance(m, dict) and m.get("path") == path),
                  folder if folder != "." else "(root)")
        module = modules.setdefault(at, {"path": path, "does": "", "features": {}})
        features = module.setdefault("features", {})
        entry: dict[str, Any] = {"does": sketch.first_line(clone / rel), "why": "", "ac": [], "code": [rel]}
        if tests.get(stem):
            entry["tests"] = tests[stem]
        key = stem if stem not in features else Path(rel).name
        features[key] = entry
        out.append(f"{at}.{key}")
    return out


def link_tests(data: dict[str, Any], added: list[str]) -> None:
    """A new test file joins the tests of each feature whose code stem it is named after."""
    for rel in (p for p in added if is_test(p) and is_code(p)):
        stem = sketch.STEM.sub("", Path(rel).stem)
        for _, e in entries(data):
            have = semantic.listed(e.get("tests"))
            if rel not in have and any(Path(c).stem == stem for c in semantic.listed(e.get("code"))):
                e["tests"] = have + [rel]


def behaviours(data: dict[str, Any], clone: Path, touched: set[str]) -> tuple[list[str], list[str]]:
    """Carry the behaviours whose test imports a touched file into the ac and the empty why of the features that hold
    it; returns (the lines added, the touched features that keep no ac)."""
    graph = codemap.graph(clone)
    seen: list[str] = []
    marked = {name for name, e in entries(data) if touched & set(semantic.listed(e.get("code")))}
    for bid, b in register(clone).items():
        imported = set().union(*(graph.get(str(t).split("#")[0], set()) for t in b.get("tests") or []))
        for name, e in entries(data):
            if name not in marked or not imported & set(semantic.listed(e.get("code"))):
                continue
            rules = semantic.listed(e.get("ac"))
            if not any(r.endswith(f"[from {bid}]") for r in rules):
                e["ac"] = rules + [f"{b.get('what', bid)} [from {bid}]"]
                seen.append(f"{name} <- {bid}")
            if not str(e.get("why") or "").strip() and b.get("why"):
                e["why"] = str(b["why"])
    return seen, [n for n, e in entries(data) if n in marked and not semantic.listed(e.get("ac"))]


def sync(rmap: dict[str, Any], clone: str, url: str, by: str) -> dict[str, Any]:
    """Bring a repository's map up to the clone's HEAD and add its checkpoint row.

    Args:
        rmap: the repository's map (semantic.repo_map).
        clone: its clone on this machine.
        url: its URL.
        by: who syncs (the row's by).

    Returns:
        {file, since, commit, files, renamed, added, ac, uncovered, row}.

    Raises:
        semantic.ContextError: the clone has no commit.
    """
    root, data = Path(clone), rmap["map"]
    commit = head(root)
    if not commit:
        raise semantic.ContextError(f"{clone} has no commit: sync reads the code at HEAD")
    branch = str(git(root, "rev-parse", "--abbrev-ref", "HEAD")).strip()
    log = Path(rmap["folder"]) / rmap["name"] / checkpoints.FILE
    prev = checkpoints.last(log, repo_key(url) or url, branch)
    since = prev["commit"] if prev else None
    rows = changes(root, since)
    renamed = [(o, n) for s, o, n in rows if s == "R"]
    before = json.dumps(data, sort_keys=True)
    for old, new in renamed:
        for _, e in entries(data):
            for key in ("code", "tests"):
                if key in e:
                    e[key] = moved(e[key], old, new)
    for s, old, new in (r for r in rows if r[0] in "MR"):
        was, now = old_doc(root, since, old), sketch.first_line(root / new)
        for _, e in entries(data):
            if was != now and new in semantic.listed(e.get("code")) and str(e.get("does") or "") == was:
                e["does"] = now
    drafted = add_features(data, root, [n for s, _, n in rows if s == "A"])
    link_tests(data, [n for s, _, n in rows if s == "A"])
    touched = {n for s, _, n in rows if s in "AMR" and is_code(n) and not is_test(n)}
    lines, uncovered = behaviours(data, root, touched)
    if json.dumps(data, sort_keys=True) != before:
        sha = semantic.save(rmap)
    else:
        sha = semantic.digest(rmap)
    row = checkpoints.add(log, repo_key(url) or url, branch, commit, sha, by)
    return {"file": rmap["file"], "since": since, "commit": commit, "files": len(rows), "renamed": renamed,
            "added": drafted, "ac": lines, "uncovered": uncovered, "row": row}
