"""Rules: the user's standing rules, kept so that a later session knows them without being told again
(sessions.resume gives them). A rule is a pl_notes row of kind RULE: key its id, target the turn it came from, text the
user's words. A rule ends with a row of kind DROPPED whose key is its id; nothing is deleted. Rules are the user's, not
a session's: every rule the ledger or the memory holds is in force until a drop in either ends it. Every copy for the
store keeps these rows however old (export.RESUME_SET)."""
from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Sequence
from typing import Any, Optional

from harness.utils.contracts import now
from harness.utils.ledger import activity
from harness.utils.ledger.join import memory_of
from harness.utils.ledger.mask import stored
from harness.utils.shapes import PlanStore

RULE, DROPPED = "user.rule", "user.rule_dropped"
MOST = 2000  # the most characters of one rule


def standing(cons: Sequence[sqlite3.Connection]) -> list[dict[str, Any]]:
    """The rules in force across the ledger and the memory: each rule once, none that a drop in either ended.

    Args:
        cons: connections to the ledger and the memory (each of the ledger's schema).

    Returns:
        {id, text, turn, sid, at} per rule in force, oldest first.
    """
    held: dict[str, dict[str, Any]] = {}
    dropped: set[str] = set()
    for con in cons:
        dropped |= {str(r[0]) for r in con.execute("SELECT key FROM pl_notes WHERE kind = ?", (DROPPED,))}
        for key, text, turn, sid, at in con.execute("SELECT key, text, target, sid, at FROM pl_notes WHERE kind = ? "
                                                    "ORDER BY at, rowid", (RULE,)):
            held.setdefault(str(key), {"id": str(key), "text": text, "turn": turn, "sid": sid, "at": at})
    # a tie in the same second keeps the order the rows were written (a stable sort), never the random id's
    return sorted((r for k, r in held.items() if k not in dropped), key=lambda r: r["at"])


def keep(port: PlanStore, sid: str, text: str, turn: int = 0) -> tuple[str, bool]:
    """Keep a standing rule in the user's words; the same words in force already are kept once.

    Args:
        port: the ledger port.
        sid: the session that heard the rule.
        text: the user's words (spaces folded, masked).
        turn: the turn the words came from; 0 for the session's newest turn.

    Returns:
        (the rule's id, True when it is new).

    Raises:
        ValueError: no words, or more than MOST characters.
    """
    words = " ".join(str(text or "").split())
    kept, chars, cut = stored(words, MOST)
    if not kept:
        raise ValueError("a rule needs the user's words (text)")
    if cut:
        raise ValueError(f"a rule is at most {MOST} characters; this one has {chars}: keep its point only")

    def change(con: sqlite3.Connection, rec: Any) -> tuple[str, bool]:
        same = next((r for r in standing([con]) if r["text"] == kept), None)
        if same:
            return same["id"], False
        rid = "r" + uuid.uuid4().hex[:8]
        con.execute("INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES (?, ?, ?, ?, ?, '', ?, ?)",
                    (uuid.uuid4().hex, RULE, str(turn or activity.turn_now(con, sid)), rid, kept, sid, now()))
        return rid, True
    return port.write(change)


def memory(port: PlanStore) -> Optional[sqlite3.Connection]:
    """The memory beside the ledger (utils/ledger/join.py), open read only.

    Args:
        port: the ledger port.

    Returns:
        A connection; None when there is no memory yet.
    """
    path = memory_of(port.path)
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True) if path.exists() else None


def in_force(port: PlanStore) -> list[dict[str, Any]]:
    """The rules in force across this ledger and its memory (standing).

    Args:
        port: the ledger port.

    Returns:
        {id, text, turn, sid, at} per rule, oldest first.
    """
    mem = memory(port)
    try:
        return port.read(lambda con: standing([con] + ([mem] if mem else []))) or []
    finally:
        if mem:
            mem.close()


def drop(port: PlanStore, sid: str, rid: str) -> str:
    """End a rule, kept in this ledger or in the memory: a DROPPED row with its id; the rule's own row stays.

    Args:
        port: the ledger port.
        sid: the session that ends it.
        rid: the rule's id.

    Returns:
        The words of the rule ended.

    Raises:
        ValueError: no rule in force has that id.
    """
    found = next((r for r in in_force(port) if r["id"] == rid), None)
    if not found:
        raise ValueError(f"no rule in force has the id {rid!r}: sessions.resume lists the rules with their ids")
    port.write(lambda con, rec: con.execute(
        "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES (?, ?, ?, ?, '', '', ?, ?)",
        (uuid.uuid4().hex, DROPPED, str(activity.turn_now(con, sid)), rid, sid, now())))
    return str(found["text"])


def lines(rules: list[dict[str, Any]]) -> list[str]:
    """The rules as the model reads them.

    Args:
        rules: rules in force (standing).

    Returns:
        One line per rule: its id and the user's words; ["(no standing rule is kept)"] for none.
    """
    return [f"- [{r['id']}] {r['text']}" for r in rules] or ["(no standing rule is kept)"]
