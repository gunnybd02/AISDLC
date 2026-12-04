"""backfill: fill the empty ac of a map's features from the repository's behaviour registry (.claude/project/
behaviors.json), read from git at the sync's commit, never from the working tree. The rule is strict: an active
behaviour adds its what [from id] to a feature that keeps no ac only through a test of it that is named after one of
the feature's code files (test_<stem>) and imports that file. With no registry at the commit nothing is drafted, and
the answer says so. Also the cap of an answer's list: at most 20 names, then (+N more)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from harness.utils.context import semantic, sketch, sync

REGISTRY = ".claude/project/behaviors.json"
LIMIT = 20


def capped(lines: list[str]) -> list[str]:
    """At most LIMIT lines, then one (+N more) for the rest."""
    return lines[:LIMIT] + ([f"  (+{len(lines) - LIMIT} more)"] if len(lines) > LIMIT else [])


def registry(clone: Path, commit: str) -> dict[str, dict[str, Any]]:
    """The registry's behaviours at a commit ({id: entry}); {} for none, or one that does not parse."""
    try:
        found = json.loads(sync.show(clone, commit, REGISTRY) or "{}").get("behaviors")
    except (ValueError, AttributeError):
        return {}
    return {str(k): v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


def fill(data: dict[str, Any], clone: Path, commit: str) -> tuple[list[str], str]:
    """Draft the registry's active behaviours into the empty ac of the features they match; returns (the lines
    added as 'feature <- id', a sentence saying why nothing was read, "" when the registry was)."""
    found = registry(clone, commit)
    if not found:
        return [], f"no registry ({REGISTRY}) at {commit[:12]}: nothing drafted"
    files = sync.files_at(clone, commit)
    given = {str(t).split("#")[0] for b in found.values() if b.get("status") == "active"
             for t in semantic.listed(b.get("tests"))}
    imported = sync.imports_at(clone, commit, files, sorted(given))
    out = []
    for name, entry in sync.entries(data):
        if semantic.listed(entry.get("ac")):
            continue
        code = semantic.listed(entry.get("code"))
        for bid, b in found.items():
            if b.get("status") != "active":
                continue
            tests = [str(x).split("#")[0] for x in semantic.listed(b.get("tests"))]
            if any(sketch.STEM.sub("", Path(t).stem) == Path(c).stem and c in imported.get(t, set())
                   for t in tests for c in code):
                entry["ac"] = semantic.listed(entry.get("ac")) + [f"{b.get('what') or bid} [from {bid}]"]
                out.append(f"{name} <- {bid}")
    return out, ""
