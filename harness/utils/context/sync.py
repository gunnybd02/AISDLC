"""sync: the map follows the code. From the last row of the context folder's checkpoints.csv for the repository (utils/
context/checkpoints.py; with none, every code file) to a commit (HEAD by default), read from git at that commit and
never from the working tree, the changes taken from the merge-base (since...commit): a renamed file moves its path in
the code and tests of the feature that holds it; a new code file gets a draft feature in its folder's module; a does
line still equal to the old docstring follows the new one; a behaviour the caller gives, whose test imports a touched
file, adds its what [from id] to the feature's ac (once) and fills an empty why. A touched feature that keeps no ac
is named, with the note call that writes it. Only paths and these lines change."""
from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any, Optional

from harness.utils.context import checkpoints, codemap, semantic, sketch
from harness.utils.git.github import repo_key
from harness.utils.git.run import GitError, git
from harness.utils.plan.files import is_test
from harness.utils.plan.stop import is_code


def show(clone: Path, commit: str, path: str) -> str:
    """A file's text at a commit ("" when the commit does not hold it)."""
    try:
        return str(git(clone, "show", f"{commit}:{path}"))
    except GitError:
        return ""


def doc_of(text: str) -> str:
    """The first docstring line of Python source; "" for none or text that does not parse."""
    try:
        doc = (ast.get_docstring(ast.parse(text)) or "").strip()
    except (SyntaxError, ValueError):
        return ""
    return doc.splitlines()[0].strip() if doc else ""


def does_at(clone: Path, commit: str, path: str) -> str:
    """The docstring line a Python file has at a commit ("" for none or another language)."""
    return doc_of(show(clone, commit, path)) if path.endswith(".py") else ""


def files_at(clone: Path, commit: str) -> list[str]:
    """Every file of a commit (paths from the root)."""
    return [p for p in str(git(clone, "ls-tree", "-r", "--name-only", commit)).splitlines() if p]


def changes(clone: Path, since: Optional[str], commit: str) -> tuple[list[tuple[str, str, str]], Optional[str]]:
    """((status, old path, new path) of the files changed from the merge-base of since and commit to commit, the
    merge-base). Status is A, M, D or R. With no since (or one the clone does not know) every file of the commit is A
    and there is no base."""
    if since:
        try:
            base = str(git(clone, "merge-base", since, commit)).strip()
            lines = str(git(clone, "diff", "--name-status", "-M", f"{since}...{commit}")).splitlines()
            rows = [line.split("\t") for line in lines if line.strip()]
            return [(r[0][0], r[1], r[-1]) for r in rows if len(r) >= 2], base
        except GitError:
            pass
    return [("A", p, p) for p in files_at(clone, commit)], None


def entries(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(module.feature, entry) of every feature of a map's data, the entries themselves (to change in place)."""
    return [(f"{m}.{k}", e) for m, mod in (data.get("modules") or {}).items() if isinstance(mod, dict)
            for k, e in (mod.get("features") or {}).items() if isinstance(e, dict)]


def moved(value: Any, old: str, new: str) -> Any:
    """A code or tests entry (one text or a list) with the path old replaced by new."""
    if isinstance(value, list):
        return [new if str(v) == old else v for v in value]
    return new if str(value) == old else value


def add_features(data: dict[str, Any], clone: Path, commit: str, files: list[str], added: list[str]) -> list[str]:
    """Draft a feature for each new code file the map holds in no feature; returns their names."""
    held = {p for _, e in entries(data) for p in semantic.listed(e.get("code"))}
    tests: dict[str, list[str]] = {}
    for rel in files:
        if is_code(rel) and is_test(rel):
            tests.setdefault(sketch.STEM.sub("", Path(rel).stem), []).append(rel)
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
        features = modules.setdefault(at, {"path": path, "does": "", "features": {}}).setdefault("features", {})
        entry: dict[str, Any] = {"does": does_at(clone, commit, rel), "why": "", "ac": [], "code": [rel]}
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


def imports_at(clone: Path, commit: str, files: list[str], tests: list[str]) -> dict[str, set[str]]:
    """The files of the commit each given test file imports directly (read with git show at the commit), and the files
    the fast runner's map (codemap.fast_reads) saw it read; with no map, the imports alone."""
    fast = codemap.fast_reads(clone)
    present = set(files)
    py = [f for f in files if f.endswith(".py")]
    by_name = {n: r for r in py for n in codemap.module_names(r)}
    out: dict[str, set[str]] = {}
    for rel in tests:
        try:
            named = codemap.targets(ast.parse(show(clone, commit, rel)), rel)
        except (SyntaxError, ValueError):
            named = []
        seen = fast.get(rel[:-3].replace("/", ".")) if rel.endswith(".py") else None
        read = ({r for r in (seen.get("reads") or []) if isinstance(r, str) and r in present}
                if isinstance(seen, dict) else set())
        out[rel] = ({by_name[n] for n in named if n in by_name
                     and not any(m.startswith(n + ".") and m in by_name for m in named)} | read) - {rel}
    return out


def behaviours(data: dict[str, Any], given: list[dict[str, Any]], imported: dict[str, set[str]],
               touched: set[str]) -> tuple[list[str], list[str], list[str]]:
    """Carry each behaviour the caller gave ({id, what, why, tests}) whose test imports a touched file into the ac and
    the empty why of the features holding that file; returns (the lines added, the touched features that keep no ac,
    the ids of the behaviours whose tests import no touched file: drafted nowhere)."""
    marked = {name for name, e in entries(data) if touched & set(semantic.listed(e.get("code")))}
    seen: list[str] = []
    nowhere: list[str] = []
    for b in given:
        bid = str(b.get("id") or "")
        reach = set().union(*(imported.get(str(t).split("#")[0], set()) for t in b.get("tests") or [])) & touched
        placed = False
        for name, e in entries(data):
            if not bid or name not in marked or not reach & set(semantic.listed(e.get("code"))):
                continue
            placed = True
            rules = semantic.listed(e.get("ac"))
            if not any(r.endswith(f"[from {bid}]") for r in rules):
                e["ac"] = rules + [f"{b.get('what') or bid} [from {bid}]"]
                seen.append(f"{name} <- {bid}")
            if not str(e.get("why") or "").strip() and b.get("why"):
                e["why"] = str(b["why"])
        if bid and not placed:
            nowhere.append(bid)
    return seen, [n for n, e in entries(data) if n in marked and not semantic.listed(e.get("ac"))], nowhere


def sync(rmap: dict[str, Any], clone: str, url: str, by: str, behaviours_given: Optional[list[dict[str, Any]]] = None,
         commit: str = "HEAD", branch: Optional[str] = None, own: bool = False) -> dict[str, Any]:
    """Bring a repository's map up to a commit of the clone and add its checkpoint row.

    Args:
        rmap: the repository's map (semantic.repo_map).
        clone: its clone on this machine.
        url: its URL.
        by: who syncs (the row's by).
        behaviours_given: the behaviours ({id, what, why, tests}) to draft into ac and why; None or [] drafts none.
        commit: the commit the code is read at (a name or a sha; the working tree is never read).
        branch: the branch the checkpoint row names (None: the clone's current branch).
        own: the commit is one child's merge: its behaviours go only to files that merge brought in (the diff from
            its first parent), never to files merged before it.

    Returns:
        {file, since, commit, files, renamed, added, ac, uncovered, unplaced, row}.

    Raises:
        semantic.ContextError: the commit is unknown.
    """
    root, data = Path(clone), rmap["map"]
    try:
        sha = str(git(root, "rev-parse", "--verify", f"{commit}^{{commit}}")).strip()
        branch = branch or str(git(root, "rev-parse", "--abbrev-ref", "HEAD")).strip()
    except GitError:
        raise semantic.ContextError(f"{clone} has no commit {commit}: sync reads the code at a commit") from None
    log = Path(rmap["folder"]) / checkpoints.FILE
    prev = checkpoints.last(log, repo_key(url) or url, branch)
    since = prev["commit"] if prev else None
    rows, base = changes(root, since, sha)
    before = json.dumps(data, sort_keys=True)
    for old, new in ((o, n) for s, o, n in rows if s == "R"):
        for _, e in entries(data):
            for key in ("code", "tests"):
                if key in e:
                    e[key] = moved(e[key], old, new)
    for s, old, new in (r for r in rows if r[0] in "MR" and base):
        was, now = does_at(root, base, old), does_at(root, sha, new)
        for _, e in entries(data):
            if was != now and new in semantic.listed(e.get("code")) and str(e.get("does") or "") == was:
                e["does"] = now
    files = files_at(root, sha)
    adds = [n for s, _, n in rows if s == "A"]
    drafted = add_features(data, root, sha, files, adds)
    link_tests(data, adds)
    own_rows = rows
    if own:
        try:
            diff = str(git(root, "diff", "--name-status", "-M", f"{sha}^1", sha)).splitlines()
            parts = [line.split("\t") for line in diff if line.strip()]
            own_rows = [(r[0][0], r[1], r[-1]) for r in parts if len(r) >= 2]
        except GitError:
            pass  # no first parent: the commit is the whole history
    touched = {n for s, _, n in own_rows if s in "AMR" and is_code(n) and not is_test(n)}
    given = list(behaviours_given or [])
    tests = sorted({str(t).split("#")[0] for b in given for t in b.get("tests") or []})
    lines, uncovered, nowhere = behaviours(data, given, imports_at(root, sha, files, tests), touched)
    digest = semantic.save(rmap) if json.dumps(data, sort_keys=True) != before else semantic.digest(rmap)
    row = checkpoints.add(log, repo_key(url) or url, branch, sha, digest, by)
    return {"file": rmap["file"], "since": since, "commit": sha, "files": len(rows),
            "renamed": [(o, n) for s, o, n in rows if s == "R"], "added": drafted, "ac": lines,
            "uncovered": uncovered, "unplaced": nowhere, "row": row}


def after_merge(path: str, url: str, clone: str, sha: str, by: str, given: list[dict[str, Any]], base: str = "main") -> str:
    """Sync a repository's map at a merge commit with a child's behaviours, for accept.

    Args:
        path: the context folder ("" for the HARNESS_CONTEXT setting).
        url: the repository's URL.
        clone: its clone on this machine.
        sha: the merge commit.
        by: who syncs (the row's by: the plan and the child).
        given: the child's behaviours ({id, what, why, tests}).
        base: the branch the merge went into (fetched first, so the clone holds the commit).

    Returns:
        "" when there is no context folder or no map of the repository (nothing is changed); else one line saying what
        was synced, or why it could not be (the merge itself stands).
    """
    try:
        rmap = semantic.repo_map(path, url)
    except semantic.ContextError:
        return ""
    try:
        try:
            git(Path(clone), "fetch", "origin", base)
        except GitError:
            pass  # the commit may already be here; sync names it when it is not
        done = sync(rmap, clone, url, by, given, sha, base, True)
    except (semantic.ContextError, GitError, OSError, ValueError) as e:
        return f"Map sync failed after the merge (the merge stands): {str(e).splitlines()[0][:200] if str(e) else e!r}"
    line = (f"Map synced at {sha[:12]} ({len(done['ac'])} rules drafted, {len(done['added'])} features added; "
            f"by {by}).")
    if done["unplaced"]:
        line += f" ACs drafted nowhere (their tests import none of the child's changed files): {', '.join(done['unplaced'])}."
    return line
