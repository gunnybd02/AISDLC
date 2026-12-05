"""backfill: sync fills a feature's empty ac from the repository's behaviour registry (.claude/project/behaviors.json),
read from git at the sync's commit and never from the working tree. The rule is strict: an active behaviour is drafted
onto a feature (as 'what [from id]') only when one of its tests is named after the feature's code file (test_<stem>)
and imports that file. Nothing else is drafted; with no registry at the commit nothing is drafted and that is said.
Also the cap on the names a sync answers (20 of each kind, then '(+N more)')."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from harness.utils.context import checkpoints, semantic, sketch, sync
from harness.utils.git.github import repo_key
from harness.utils.git.run import git

REGISTRY = ".claude/project/behaviors.json"
LIMIT = 20


def active(text: str) -> Optional[list[dict[str, Any]]]:
    """The active behaviours ({id, what, why, tests}) of registry text; None when it is empty or not a registry."""
    try:
        found = (json.loads(text) or {}).get("behaviors")
    except (ValueError, AttributeError):
        return None
    if not isinstance(found, dict):
        return None
    return [{"id": bid, "what": b.get("what"), "why": b.get("why"), "tests": b.get("tests") or []}
            for bid, b in found.items() if isinstance(b, dict) and b.get("status") == "active"]


def tests_of(behaviours: list[dict[str, Any]]) -> list[str]:
    """The test files (no #name) the behaviours name, sorted."""
    return sorted({str(t).split("#")[0] for b in behaviours for t in b.get("tests") or []})


def draft(entries: list[tuple[str, dict[str, Any]]], behaviours: list[dict[str, Any]],
          imported: dict[str, set[str]]) -> list[str]:
    """Add 'what [from id]' to the empty ac of each feature whose code file one test of the behaviour imports and is
    named after; returns the lines '<feature> <- <id>'."""
    out = []
    for name, entry in entries:
        if semantic.listed(entry.get("ac")):
            continue
        codes = semantic.listed(entry.get("code"))
        rules = []
        for b in behaviours:
            bid = str(b.get("id") or "")
            tests = [str(x).split("#")[0] for x in b.get("tests") or []]
            fits = any(sketch.STEM.sub("", Path(t).stem) == Path(c).stem and c in imported.get(t, set())
                       for t in tests for c in codes)
            if bid and fits:
                rules.append(f"{b.get('what') or bid} [from {bid}]")
                out.append(f"{name} <- {bid}")
        if rules:
            entry["ac"] = rules
    return out


def capped(lines: list[str]) -> list[str]:
    """At most LIMIT lines, then '  (+N more)'."""
    if len(lines) <= LIMIT:
        return lines
    return lines[:LIMIT] + [f"  (+{len(lines) - LIMIT} more)"]


def from_ledger(found: dict[str, Any], files: list[str], skip: set[str]) -> list[dict[str, Any]]:
    """The ledger behaviours (grants.replay of pl_behaviors: {id: behaviour}) that may be drafted: active, not in skip
    (the ids the registry file holds), with tests and every test a file at the commit."""
    have = set(files)
    out = []
    for bid, b in sorted(found.items()):
        tests = [str(t).split("#")[0] for t in b.get("tests") or []]
        if bid in skip or b.get("status") != "active" or not tests or any(t not in have for t in tests):
            continue
        out.append({"id": bid, "what": b.get("what"), "why": b.get("why"), "tests": b.get("tests") or []})
    return out


def fill(rmap: dict[str, Any], clone: str, url: str, sha: str, by: str,
         ledger: Optional[dict[str, Any]] = None) -> tuple[list[str], str, dict[str, int]]:
    """Fill the empty ac of the map (just synced to the commit sha) from the registry at that commit, then from the
    ledger's behaviours, and save it.

    Args:
        rmap: the repository's map, already synced to sha.
        clone: its clone on this machine.
        url: its URL.
        sha: the commit the registry and the code are read at.
        by: who syncs (the checkpoint row's by).
        ledger: {id: behaviour} replayed from the ledger's pl_behaviors; None reads none.

    Returns:
        (the lines '<feature> <- <id>' drafted, the sentence saying why the file drafted nothing: "" when a registry
        was read, {"file": n, "ledger": n}: the behaviours taken from each source; an id in both counts once, in the file).
        When the map changed, a checkpoint row of the commit with the new map's digest is added.
    """
    root = Path(clone)
    file = active(sync.show(root, sha, REGISTRY))
    said = "" if file is not None else f"no registry {REGISTRY} at {sha[:12]}: nothing drafted from it"
    file = file or []
    files = sync.files_at(root, sha)
    more = from_ledger(ledger or {}, files, {str(b["id"]) for b in file})
    counts = {"file": len(file), "ledger": len(more)}
    if not file and not more:
        return [], said, counts
    data = rmap["map"]
    before = json.dumps(data, sort_keys=True)
    imported = sync.imports_at(root, sha, files, tests_of(file + more))
    lines = draft(sync.entries(data), file + more, imported)
    if json.dumps(data, sort_keys=True) != before:
        digest = semantic.save(rmap)
        branch = str(git(root, "rev-parse", "--abbrev-ref", "HEAD")).strip()
        checkpoints.add(Path(rmap["folder"]) / checkpoints.FILE, repo_key(url) or url, branch, sha, digest, by)
    return lines, said, counts
