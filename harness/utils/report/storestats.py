"""Storestats (plan 229): the store part of a report, from what the hook kept of the store's answers and what the memory
holds: the ledger copies by kind (session, plan, parent, child), how many the memory holds, how many are this session's
own (its ledger holds their rows), how many are still missing, the folders they sit in, the bytes and copies of the
newest listing, and the copies per day of their names (a copy's name holds its UTC day)."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from harness.utils.ledger import join, storeplans
from harness.utils.report.load import own_copies
from harness.utils.shapes import PlanStore

KINDS = ("session", "plan", "parent", "child")
DAY = re.compile(r"-(\d{4}-\d{2}-\d{2})-\d{4}-\d+\.db\.")  # the UTC day in a copy's short name
OLD_DAY = re.compile(r"__(\d{4})(\d{2})(\d{2})T\d{6}Z__")  # the UTC day in a copy named the long way (plan 230)


def day_of(title: str) -> str:
    """The UTC day a copy's name holds, short or long way: 2026-12-02; "" for none."""
    if m := DAY.search(title):
        return m.group(1)
    return "-".join(m.groups()) if (m := OLD_DAY.search(title)) else ""


def analyze(port: PlanStore) -> dict[str, Any]:
    """The store numbers of a report.

    Args:
        port: the ledger port.

    Returns:
        {copies, kinds, loaded, own, missing, folders, listed, bytes, first, last, days}: kinds counts each kind of
        KINDS and "old", the copies named the long way; listed and bytes are the newest listing's (0 with none); first
        and last are days ("" with no copy); days is {day: copies} in order.
    """
    kept = storeplans.copies(port, old=True)
    have, own = join.drive_ids(port.path), own_copies(port)
    listed = storeplans.listing(port, 0) or {"files": 0, "bytes": 0}
    days = Counter(d for c in kept if (d := day_of(c["title"])))
    loaded = sum(1 for c in kept if c["id"] in have)
    kinds = {k: sum(1 for c in kept if c["title"].startswith(k + "-")) for k in KINDS}
    kinds["old"] = len(kept) - sum(kinds.values())
    return {"copies": len(kept), "kinds": kinds,
            "loaded": loaded, "own": len(own),
            "missing": sum(1 for c in kept if c["id"] not in have and c["id"] not in own),
            "folders": len({c["parent"] for c in kept}), "listed": int(listed["files"]), "bytes": int(listed["bytes"]),
            "first": min(days) if days else "", "last": max(days) if days else "", "days": dict(sorted(days.items()))}


def text(found: dict[str, Any]) -> list[str]:
    """The store numbers as one markdown line."""
    kinds = ", ".join(f"{n} {k}" for k, n in found["kinds"].items() if n)
    return [f"Store: {found['copies']} ledger copies ({kinds or 'none'}) in {found['folders']} folders, "
            f"{found['bytes'] / 1e6:.1f} MB listed, {found['first'] or '?'} to {found['last'] or '?'}; in the memory "
            f"{found['loaded']}, this session's own {found['own']}, missing {found['missing']}."]
