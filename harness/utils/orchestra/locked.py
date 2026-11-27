"""Locked: what is left of the locked-test way (docs/locked-tests-removal.md). The parent no longer locks tests (the
lock action, the check's own copy and the start commit's tests are gone); this module stays only for the readers of old
data: cardsync and issues read the ticket's old lock, and register.py imports on_origin from here, where it is taken
from fetch.py. The child's side (lockchild) removes the rest."""
from __future__ import annotations

from typing import Optional

from harness.utils.orchestra.fetch import in_unit, on_origin  # noqa: F401  (they live in fetch.py)
from harness.utils.shapes import Ticket

LOCK = "lock"  # the ticket's key of an old plan: {"units": [{repo, path, base, files: {path: hash}}], "at"}
FILE = "lock.file"  # pl_notes of an old parent: target = the path as the card names it, key = its hash, text = it


def locked_files(ticket: Optional[Ticket]) -> dict[str, str]:
    """The files the parent locked, with their content hashes.

    Args:
        ticket: the parent's ticket.

    Returns:
        {path as the cards name it: hash}; {} when nothing is locked.
    """
    held = (ticket or {}).get(LOCK) or {}
    return {p: h for unit in held.get("units", []) for p, h in unit.get("files", {}).items()}
