"""The registry of sessions (ledger table pl_sessions, schema version 3).

One row per session the harness heard of: sid, host (cloud), role (self, child, peer), parent, plan, model, state
(starting, running, waiting, ended, archived), first and last seen, cost. The hook keeps it from the answers of the
platform's create_session, get_session, list_sessions and archive_session; the platform stays the truth for a state,
the registry keeps what the harness saw and when. A session's row is updated, never doubled: the newest answer gives
its state and last seen. An answer that names no session keeps no row. Only ids, states, model names and numbers are
read from an answer; none of its words (titles, prompts) are kept, but this session's own app title, which names its
row in the sessions index (utils/sessions/names.py, plan 214)."""
from __future__ import annotations

import re
import time
from typing import Any

from harness.utils.ledger import childcost, store
from harness.utils.sessions import names
from harness.utils.sessions.cloud import cloud_id

STATES = {"starting": "starting", "pending": "starting", "queued": "starting", "initializing": "starting",
          "running": "running", "working": "running", "active": "running", "in_progress": "running",
          "waiting": "waiting", "blocked": "waiting", "review_ready": "waiting", "idle": "waiting",
          "completed": "ended", "ended": "ended", "failed": "ended", "stopped": "ended", "done": "ended",
          "archived": "archived"}
COLUMNS = ("sid", "host", "role", "parent", "plan", "model", "state", "first_at", "last_at", "cost_usd")


def about_sessions(tool: Any) -> bool:
    """Whether a tool name is the cloud server's create_session, get_session, list_sessions or archive_session."""
    return re.fullmatch(r"mcp__.+__(create|get|archive)_session|mcp__.+__list_sessions", str(tool or ""), re.S) is not None


def words(value: Any) -> list[str]:
    """Every text in a tool's answer, however it is nested."""
    found, todo = [], [value]
    while todo:
        item = todo.pop(0)
        if isinstance(item, str):
            found.append(item)
        elif isinstance(item, dict):
            todo = list(item.values()) + todo
        elif isinstance(item, (list, tuple)):
            todo = list(item) + todo
    return found


def sid_of(value: Any) -> str:
    """A platform session id, else ''."""
    return value if isinstance(value, str) and childcost.SESSION.match(value) else ""


def word_of(value: Any) -> str:
    """A status word as STATES knows it: lower case, without the platform's SESSION_STATUS_BUCKET_ or SESSION_STATUS_
    prefix (plan 153: the platform sends SESSION_STATUS_IDLE, SESSION_STATUS_BUCKET_COMPLETED and the like)."""
    return value.lower().removeprefix("session_status_bucket_").removeprefix("session_status_") \
        if isinstance(value, str) else ""


def state_of(d: dict[str, Any]) -> str:
    """The registry state of a session dict, read through STATES: archived (its session_status) wins, then its bucket,
    then its session_status, status or state; else ''."""
    if word_of(d.get("session_status")) == "archived":
        return "archived"
    for key in ("status_bucket", "session_status", "status", "state"):
        word = word_of(d.get(key))
        if word in STATES:
            return STATES[word]
    return ""


def model_of(d: dict[str, Any]) -> str:
    """The model id a session dict names, else ''."""
    context = d.get("session_context")
    for value in ((context or {}).get("model") if isinstance(context, dict) else None, d.get("configured_model"),
                  d.get("model")):
        if isinstance(value, str) and childcost.MODEL.match(value):
            return value
    return ""


def cost_of(d: dict[str, Any]) -> float:
    """The cost_usd a session dict holds (itself or in its usage), else -1."""
    meta, found = d.get("external_metadata"), []
    for host in (d, d.get("usage"), meta.get("usage") if isinstance(meta, dict) else None):
        value = childcost.number(host.get("cost_usd")) if isinstance(host, dict) else None
        if value is not None:
            found.append(value)
    return found[0] if found else -1.0


def sessions(response: Any) -> list[dict[str, Any]]:
    """The sessions an answer shows: [{sid, state, model, parent, cost}], one per distinct id, the first reading kept.

    A dict counts as a session when its id (id, session_id) is a platform session id; a dict inside it that is itself
    a session (a list_sessions row) is read on its own."""
    tops = [] if isinstance(response, str) else [response]
    tops += [top for text in words(response) for top in childcost.objects(text)]
    found: dict[str, dict[str, Any]] = {}
    for top in tops:
        for d in childcost.walk(top):
            sid = sid_of(d.get("session_id")) or sid_of(d.get("id"))
            if not sid or sid in found:
                continue
            found[sid] = {"sid": sid, "state": state_of(d), "model": model_of(d), "cost": cost_of(d),
                          "parent": sid_of(d.get("parent_session_id")) or sid_of(d.get("parent"))}
    return list(found.values())


def owner(port: Any, sid: str) -> tuple[str, str]:
    """(role, plan) of a session: self for this cloud session, child and its plan number when a child of a plan runs in
    it, else peer and ''."""
    if sid == cloud_id():
        return "self", ""
    for r in port.rows("SELECT plan_id FROM pl_children WHERE sid = ? ORDER BY at DESC, rowid DESC LIMIT 1", (sid,)):
        return "child", str(r["plan_id"])
    return "peer", ""


def upsert(con: Any, row: dict[str, Any], now: int) -> None:
    """Write one session's row: new, or the same row updated (first seen kept; an empty or unknown part keeps what the
    row already had; the state and last seen are the newest answer's)."""
    con.execute(
        "INSERT INTO pl_sessions (sid, host, role, parent, plan, model, state, first_at, last_at, cost_usd) "
        "VALUES (?, 'cloud', ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(sid) DO UPDATE SET "
        "role = CASE WHEN excluded.role = 'peer' THEN pl_sessions.role ELSE excluded.role END, "
        "parent = CASE WHEN excluded.parent = '' THEN pl_sessions.parent ELSE excluded.parent END, "
        "plan = CASE WHEN excluded.plan = '' THEN pl_sessions.plan ELSE excluded.plan END, "
        "model = CASE WHEN excluded.model = '' THEN pl_sessions.model ELSE excluded.model END, "
        "state = CASE WHEN excluded.state = '' THEN pl_sessions.state ELSE excluded.state END, "
        "last_at = MAX(pl_sessions.last_at, excluded.last_at), "
        "cost_usd = CASE WHEN ? < 0 THEN pl_sessions.cost_usd ELSE ? END",
        (row["sid"], row["role"], row["parent"], row["plan"], row["model"], row["state"], now, now,
         max(row["cost"], 0.0), row["cost"], row["cost"]))


def keep(port: Any, event: Any) -> list[str]:
    """After a create_session, get_session, list_sessions or archive_session: keep a row for each session the answer shows.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of any tool.

    Returns:
        [] always: the rows are written, nothing is told.
    """
    if event.kind != "PostToolUse" or not about_sessions(event.tool):
        return []
    names.keep_title(port, event)
    archived = str(event.tool).endswith("__archive_session")
    asked = sid_of((event.input if isinstance(event.input, dict) else {}).get("session_id"))
    rows = sessions(event.response)
    if asked:  # a call about one session names it; another session inside the answer is that one's parent or sibling
        rows = [r for r in rows if r["sid"] == asked]
    elif str(event.tool).endswith(("__get_session", "__archive_session")):
        rows = rows[:1]
    for row in rows:
        row["role"], row["plan"] = owner(port, row["sid"])
        if archived:
            row["state"] = "archived"
    if not rows:
        return []
    now = int(time.time() * 1000)

    def write(con: Any, _rec: Any) -> None:
        for row in rows:
            upsert(con, row, now)
    port.write(write)
    return []


def listed(port: Any) -> list[dict[str, Any]]:
    """Every row of the registry, newest seen first, as dicts of COLUMNS."""
    return [{c: r[c] for c in COLUMNS} for r in port.rows(
        f"SELECT {', '.join(COLUMNS)} FROM pl_sessions ORDER BY last_at DESC, sid")]


def known(port: Any, sid: str) -> bool:
    """Whether the registry holds a row for the session."""
    return bool(port.rows("SELECT 1 AS x FROM pl_sessions WHERE sid = ?", (sid,)))


HANDOVER = "session.handover"  # the kind of the note that keeps why a session was handed over


def handover(port: Any, sid: str, why: str) -> str:
    """Mark a registered session handed over (state handed_over) and keep why as a note; nothing is archived.

    Returns:
        The reason, on one line.

    Raises:
        ValueError: an empty reason or a session the registry does not know.
    """
    text = " ".join(str(why or "").split())
    if not text:
        raise ValueError("say why the session is handed over")
    if not known(port, sid):
        raise ValueError(f"the registry knows no session {sid!r}")
    now = int(time.time() * 1000)

    def write(con: Any, _rec: Any) -> None:
        con.execute("UPDATE pl_sessions SET state = 'handed_over', last_at = MAX(last_at, ?) WHERE sid = ?", (now, sid))
        store.note(con, HANDOVER, "session", sid, text[:300], None, now)
    port.write(write)
    return text
