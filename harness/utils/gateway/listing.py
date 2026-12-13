"""How a tool listing (what tools/list shows: name, description, inputSchema of each tool) changed between two releases.
same: nothing. added: a new tool, a new optional argument, other words. breaking: a tool or an argument is gone, an
argument became required or changed its type: a client that still holds the old list could call what no longer fits."""
from __future__ import annotations

import json
from typing import Any

SAME, ADDED, BREAKING = "same", "added", "breaking"
SHORT = 300


def by_name(listing: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The tools of a listing by name.

    Args:
        listing: the tools as tools/list shows them.

    Returns:
        {name: the tool's entry}.
    """
    return {str(t.get("name")): t for t in listing}


def props_of(tool: dict[str, Any]) -> dict[str, Any]:
    """The arguments a tool takes, from its input schema.

    Args:
        tool: one entry of a listing.

    Returns:
        {argument: its schema}; {} for a schema with none.
    """
    schema = tool.get("inputSchema") or {}
    return schema.get("properties") or {} if isinstance(schema, dict) else {}


def required_of(tool: dict[str, Any]) -> set[str]:
    """The arguments a tool requires.

    Args:
        tool: one entry of a listing.

    Returns:
        The names in the schema's required list.
    """
    schema = tool.get("inputSchema") or {}
    return set(schema.get("required") or []) if isinstance(schema, dict) else set()


def breaks(old: dict[str, Any], new: dict[str, Any]) -> bool:
    """Whether a client that holds the old entry could make a call the new entry no longer takes.

    Args:
        old: the tool as the client knows it.
        new: the same tool in the new release.

    Returns:
        True when an argument is gone, became required, or changed its type.
    """
    before, after = props_of(old), props_of(new)
    if any(p not in after for p in before) or required_of(new) - required_of(old):
        return True
    return any(isinstance(before[p], dict) and isinstance(after[p], dict) and before[p].get("type") != after[p].get("type")
               for p in before)


def classify(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> str:
    """How the new listing differs from the old one.

    Args:
        old: the listing the client holds.
        new: the listing of the release to come.

    Returns:
        SAME, ADDED or BREAKING (the strongest found).
    """
    a, b = by_name(old), by_name(new)
    if any(n not in b or breaks(a[n], b[n]) for n in a):
        return BREAKING
    same = json.dumps(sorted(a.items()), sort_keys=True) == json.dumps(sorted(b.items()), sort_keys=True)
    return SAME if same else ADDED


def note(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> str:
    """A short text for the model naming each tool that is new or changed: the start of its context is not rewritten
    while the cache is warm, so this is how it learns the change.

    Args:
        old: the listing the client holds.
        new: the listing of the release in force.

    Returns:
        One text, or "" when nothing changed.
    """
    a, b = by_name(old), by_name(new)
    lines = []
    for name, tool in b.items():
        if name in a and json.dumps(a[name], sort_keys=True) == json.dumps(tool, sort_keys=True):
            continue
        args = ", ".join(sorted(props_of(tool))) or "none"
        kind = "changed" if name in a else "is new"
        lines.append(f"- {name} {kind}: {str(tool.get('description') or '')[:SHORT]} (arguments: {args})")
    if not lines:
        return ""
    return ("The harness's tool list changed while your context is cached, so the list above is not rewritten. "
            "What it does not say yet:\n" + "\n".join(lines))
