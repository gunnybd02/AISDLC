"""Pace (plan 219): how often a turn's end asks for the ledger's backup. Only the model's Drive tool can write to the
store, so each backup is one more call for the model; the user sets how many typed turns pass between two of them,
with no change of code:

  HARNESS_STORE_EVERY=5                    the environment's setting, for every new session
  run('ledger', 'store_every', {turns})    this machine's own setting, from now (the newest counts)

The default is 1: every typed turn ends with a backup, as since plan 212. A session's first copy is always asked at
once, so the session is in the store (and in the sessions index) from its first reply. Only the turn-end hold is paced
(due): a plan's close copy, a copy after a push and a save the user asks for are made as before. The work the store
does not hold is still counted by store.owed; due only says whether this turn's end asks for it.

The count starts at the newest copy in the session's own folder (home, plan 221), not at a plan's close copy: that
one goes to the plan's folder (layout.scope_path), while a session loaded by name is read from its own folder
(utils/sessions/resume.py). A close copy used to restart the count, so that folder got no copy for hours and a load
was that old. And once the store holds a close copy newer than the session's own newest (behind), the next turn's end
asks one session copy at once, even with no new work: the newest state is then where a load reads it.

A commit or a plan event (a step done, an approval) makes the backup due at once, whatever the pace (plan 226, moved):
the copy a takeover reads (utils/plan/takeover.py) then knows the newest finished step and approved revision."""
from __future__ import annotations

import json
import os
import time
from typing import Any, Optional

from harness.utils.ledger import store
from harness.utils.shapes import PlanStore

ENV = "HARNESS_STORE_EVERY"  # typed turns between two turn-end backups, for every session of the environment
SET = "store.every"  # pl_notes kind of this machine's own setting: key = the number; the newest row counts
LEAST, MOST = 1, 100
TYPED = [name for name, _ in store.COUNTED].index("user turn")  # the place of the typed turns in the store's mark
AT_ONCE = [[name for name, _ in store.COUNTED].index(n) for n in ("commit", "plan event")]  # plan 226: no waiting
CLOSE_NAMES = ("plan-", "parent-")  # the Drive names of the copies that go to a plan's folder (layout.short_name)
CLOSED = "a plan's close copy is in the plan's folder: one more copy keeps this session's own folder current"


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


def closes(record: dict[str, Any]) -> bool:
    """Whether a copy's record is of a plan's or an orchestra parent's close copy: one kept in the plan's folder."""
    return str(record.get("name") or "").startswith(CLOSE_NAMES)


def home(port: PlanStore) -> Optional[dict[str, Any]]:
    """The newest copy the store holds in the session's own folder: any stored copy but a plan's close copy (a
    child's copies are all in its own folder).

    Args:
        port: the harness ledger.

    Returns:
        {seq, mark} of that copy; None when the store holds none.
    """
    rows = port.rows("SELECT u.key AS seq, (SELECT e.text FROM pl_notes e WHERE e.kind = ? AND e.key = u.key ORDER BY "
                     "e.at DESC, e.rowid DESC LIMIT 1) AS record FROM pl_notes u WHERE u.kind = ? ORDER BY u.at DESC, "
                     "u.rowid DESC", (store.EXPORT, store.UPLOADED))
    for row in rows:
        record = json.loads(row["record"]) if row["record"] else {}
        if not closes(record):
            return {"seq": int(row["seq"]), "mark": record.get("mark") or [0] * len(store.COUNTED)}
    return None


def behind(port: PlanStore) -> int:
    """The close copy the session's own folder is behind: the newest stored copy, when it is a plan's close copy and no
    session copy was made after it yet (one made and not uploaded counts: the turn was held for it once).

    Args:
        port: the harness ledger.

    Returns:
        That close copy's number; 0 when the session's own folder holds the newest copy, or the store holds none.
    """
    newest, own = store.saved(port), home(port)
    if newest is None or (own and own["seq"] >= newest["seq"]):
        return 0
    later = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND CAST(key AS INTEGER) > ?",
                      (store.EXPORT, newest["seq"]))
    return 0 if any(not closes(json.loads(r["text"])) for r in later) else int(newest["seq"])


def asked_now(port: PlanStore) -> bool:
    """Whether a turn was already held for the work the ledger holds now (store.asked: the mark of now)."""
    rows = port.rows(store.NEWEST, (store.ASKED,))
    return bool(rows) and rows[0]["key"] == json.dumps(store.mark(port))


def moved(port: PlanStore) -> bool:
    """Whether a commit or a plan event (approved, delivered, dropped) was made since the newest copy in the session's
    own folder (plan 226): that copy is where a takeover reads the plan and its finished steps.

    Args:
        port: the harness ledger.

    Returns:
        True when the ledger holds more of either than that copy's mark (all of them count with no such copy).
    """
    held = list((home(port) or {}).get("mark") or []) + [0] * len(store.COUNTED)  # an older mark is shorter
    now = store.mark(port)
    return any(now[i] > held[i] for i in AT_ONCE)


def typed_since(port: PlanStore) -> int:
    """The typed turns since the newest copy the store holds in the session's own folder (home).

    Args:
        port: the harness ledger.

    Returns:
        The count; every typed turn when the store holds no such copy yet.
    """
    held = list((home(port) or {}).get("mark") or []) + [0] * len(store.COUNTED)  # an older mark is shorter
    return store.mark(port)[TYPED] - held[TYPED]


def due(port: PlanStore) -> list[str]:
    """What this turn's end is held for: the unsaved work (store.owed), when the pace says a backup is due.

    Args:
        port: the harness ledger.

    Returns:
        The words of store.owed with a pace of 1, or while the store holds no copy of this ledger yet, or once the
        typed turns since the newest copy in the session's own folder reach the pace; the unsaved work, or CLOSED
        when there is none, once after a plan's close copy (behind); the unsaved work once after a commit or a plan
        event (moved), whatever the pace; [] otherwise.
    """
    words, turns = store.owed(port), every(port)
    if store.saved(port) is None:
        return words
    if behind(port) and not asked_now(port):  # the newest state is only in a plan's folder: one session copy, at once
        return store.unsaved(port) or [CLOSED]
    if words and moved(port) and not asked_now(port):  # a step or an approval: in the store at once (plan 226)
        return words
    if not words or turns <= 1:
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
    return (f"Backup at a turn's end: {often} ({source}), counted from the newest copy in the session's own folder; a "
            "session's first copy, a plan's close and a save the user asks for are at once, and a plan's close is "
            f"followed by one session copy. Change it: run('ledger', 'store_every', {{turns}}), or {ENV} in the "
            "environment for new sessions.")
