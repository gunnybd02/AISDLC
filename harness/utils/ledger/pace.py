"""Pace (plan 219): how often a turn's end asks for the ledger's backup. Only the model's Drive tool can write to the
store, so each backup is one more call for the model; the user sets how many typed turns pass between two of them,
with no change of code:

  HARNESS_STORE_EVERY=5                    the environment's setting, for every new session
  run('ledger', 'store_every', {turns})    this machine's own setting, from now (the newest counts)

The default is 1: every typed turn ends with a backup, as since plan 212. A session's first copy is always asked at
once, so the session is in the store (and in the sessions index) from its first reply. Only the turn-end hold is paced
(due): a plan's close copy, a copy after a push and a save the user asks for are made as before. The work the store
does not hold is still counted by store.owed; due only says whether this turn's end asks for it."""
from __future__ import annotations

import os
import time

from harness.utils.ledger import store
from harness.utils.shapes import PlanStore

ENV = "HARNESS_STORE_EVERY"  # typed turns between two turn-end backups, for every session of the environment
SET = "store.every"  # pl_notes kind of this machine's own setting: key = the number; the newest row counts
LEAST, MOST = 1, 100
TYPED = [name for name, _ in store.COUNTED].index("user turn")  # the place of the typed turns in the store's mark


def valid(value: object) -> int:
    """A number of turns as a setting.

    Args:
        value: what was given (a number, or its text).

    Returns:
        The whole number, when it is from LEAST to MOST; 0 for anything else.
    """
    try:
        turns = int(str(value).strip())
    except ValueError:
        return 0
    return turns if LEAST <= turns <= MOST else 0


def kept(port: PlanStore) -> int:
    """This machine's own setting.

    Args:
        port: the harness ledger.

    Returns:
        The number of the newest store.every row; 0 when there is none.
    """
    rows = port.rows("SELECT key FROM pl_notes WHERE kind = ? ORDER BY at DESC, rowid DESC LIMIT 1", (SET,))
    return valid(rows[0]["key"]) if rows else 0


def every(port: PlanStore) -> int:
    """The typed turns between two turn-end backups, in force now.

    Args:
        port: the harness ledger.

    Returns:
        This machine's setting, else the environment's (ENV), else 1.
    """
    return kept(port) or valid(os.environ.get(ENV, "")) or LEAST


def keep(port: PlanStore, sid: str, turns: object) -> int:
    """Keep this machine's setting, in force from now.

    Args:
        port: the harness ledger.
        sid: the session that sets it.
        turns: the typed turns between two backups.

    Returns:
        The number kept.

    Raises:
        ValueError: turns is not a whole number from LEAST to MOST.
    """
    number = valid(turns)
    if not number:
        raise ValueError(f"turns is a whole number from {LEAST} to {MOST}: the typed turns between two backups")
    port.write(lambda con, rec: store.note(con, SET, "turns", number, "", sid, int(time.time() * 1000)))
    return number


def typed_since(port: PlanStore) -> int:
    """The typed turns since the newest copy the store holds.

    Args:
        port: the harness ledger.

    Returns:
        The count; every typed turn when the store holds no copy yet.
    """
    held = list((store.saved(port) or {}).get("mark") or []) + [0] * len(store.COUNTED)  # an older mark is shorter
    return store.mark(port)[TYPED] - held[TYPED]


def due(port: PlanStore) -> list[str]:
    """What this turn's end is held for: the unsaved work (store.owed), when the pace says a backup is due.

    Args:
        port: the harness ledger.

    Returns:
        The words of store.owed with a pace of 1, or while the store holds no copy of this ledger yet, or once the
        typed turns since the newest stored copy reach the pace; [] otherwise.
    """
    words, turns = store.owed(port), every(port)
    if not words or turns <= 1 or store.saved(port) is None:
        return words
    return words if typed_since(port) >= turns else []


def status(port: PlanStore) -> str:
    """The pace in words, for store_status and the answer of store_every.

    Args:
        port: the harness ledger.

    Returns:
        One line: the pace in force, where it comes from, and how to change it.
    """
    turns = every(port)
    source = ("this machine's setting" if kept(port) else f"the environment's {ENV}"
              if valid(os.environ.get(ENV, "")) else "the default")
    often = "every typed turn" if turns == 1 else f"every {turns} typed turns"
    return (f"Backup at a turn's end: {often} ({source}); a session's first copy, a plan's close and a save the user "
            f"asks for are at once. Change it: run('ledger', 'store_every', {{turns}}), or {ENV} in the environment "
            "for new sessions.")
