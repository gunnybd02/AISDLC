"""Resume (plan 212): sessions.resume loads an old session's context from the store, so the user need not say it again.
The harness cannot call Drive; each call answers the next move:
1. no store-wide newest-first search read in the last FRESH_MS: the one search to make (search_call); the hook keeps
   the copies it shows, in order (storeplans.NEWEST);
2. the newest copy that is neither this ledger's nor a child's (pick): when the memory holds no copy of its ledger at
   or after it, its download call, expected (fetch.expect), so the hook joins it into the memory;
3. the brief of the copy's session (brief), from the ledger and the memory: its rules in force, its last turns typed
   by the user with my final replies, its open plan and crew, and the user's last request.
Every copy keeps that set whole (export.RESUME_SET), so one download is enough. With sid, the brief of that session
when the ledger or the memory holds it; with turn, that turn's words and reply whole.

With name (plan 214), no store-wide search: the newest sessions index (sessions.csv: its search and download, read by
the hook) names the session's folder; one newest-first search of that folder; the download of its newest copy; the
brief. Four Drive calls at most; an unknown name answers the names the index holds."""
from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional

from harness.utils.ledger import activity, export, fetch, replies, store, storeplans
from harness.utils.plan import tickets
from harness.utils.sessions import index, rules
from harness.utils.shapes import PlanStore

FRESH_MS = 10 * 60 * 1000  # a search read longer ago is searched again: the store may hold a newer copy
SHOWN = 10  # copies the search asks for, newest first
TURNS, CUT = 10, 2000  # turns the brief gives by default (at most export.WINDOW), and the characters of each text


def search_call() -> str:
    """The one Drive search of the whole store's ledger copies, newest first.

    Returns:
        The search_files call, as words.
    """
    query = {"query": f"'{store.folder()}' in ancestors and mimeType = '{export.MIME}'", "orderBy": "modifiedTime desc",
             "pageSize": SHOWN, "excludeContentSnippets": True}
    return f"search_files {json.dumps(query)}"


def own_names(port: PlanStore) -> set[str]:
    """The short Drive names of the copies this ledger made (its store.export records).

    Args:
        port: the ledger port.

    Returns:
        The names.
    """
    out = set()
    for row in port.rows("SELECT text FROM pl_notes WHERE kind = ?", (store.EXPORT,)):
        try:
            out.add(str(json.loads(row["text"]).get("name") or ""))
        except ValueError:
            continue
    return out - {""}


def pick(port: PlanStore, shown: list[dict[str, str]]) -> Optional[dict[str, str]]:
    """The newest copy of another session: the first the search showed that this ledger did not make and that is no
    child's copy.

    Args:
        port: the ledger port.
        shown: the copies of the newest search, newest first.

    Returns:
        {id, title, parent}; None when there is none.
    """
    own = own_names(port)
    return next((c for c in shown if c["title"] not in own and not c["title"].startswith("child-")), None)


def session_of_copy(con: sqlite3.Connection, title: str) -> str:
    """The session a copy was made for, as the memory holds its record (a copy carries every store.export record of its
    ledger, so a later copy of the same ledger names it too).

    Args:
        con: the memory.
        title: the copy's short Drive name.

    Returns:
        The session id; "" when the memory holds no record of it.
    """
    row = con.execute("SELECT json_extract(text, '$.session') FROM pl_notes WHERE kind = ? AND "
                      "json_extract(text, '$.name') = ? LIMIT 1", (store.EXPORT, title)).fetchone()
    return str(row[0] or "") if row else ""


def when(at: Any) -> str:
    """A time in ms as UTC words; "?" when unknown."""
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(at) / 1000)) if at else "?"


def cut(text: Any, most: int) -> str:
    """A text cut at most characters, said so when cut."""
    words = str(text or "").strip()
    return words if len(words) <= most else f"{words[:most]} [... {len(words) - most} more characters]"


def turns_of(cons: Sequence[sqlite3.Connection], sid: str) -> dict[int, dict[str, Any]]:
    """The turns the user typed of a session, across the ledger and the memory: {n: {text, at, reply}}.

    Args:
        cons: the ledger and the memory.
        sid: the session id.

    Returns:
        Each turn once, with the newest reply any of them holds (None when none). A row stored as the user's before
        plan 213 that holds a subagent's report or a restart notice is skipped (activity.from_others).
    """
    out: dict[int, dict[str, Any]] = {}
    for con in cons:
        for n, text, at in con.execute("SELECT n, text, at FROM pl_prompts WHERE sid = ? AND from_peer = 0", (sid,)):
            if not activity.from_others(text):
                out.setdefault(int(n), {"text": text, "at": at, "reply": None})
    kept = [con for con in cons if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'pl_replies'").fetchone()]
    for n, turn in out.items():  # a memory made before plan 212 has no replies table until a join raises it
        found = [r for r in (replies.newest(con, sid, n) for con in kept) if r]
        turn["reply"] = max(found, key=lambda r: r["at"]) if found else None
    return out


def ticket_of(cons: Sequence[sqlite3.Connection], sid: str) -> Optional[dict[str, Any]]:
    """The session's newest ticket across the ledger and the memory."""
    held = [t for t in (tickets.latest(con, sid) for con in cons) if t]
    return max(held, key=lambda t: int(t.get("seq") or 0)) if held else None


def work_lines(ticket: Optional[dict[str, Any]]) -> list[str]:
    """Its open work, from its newest ticket: the plan in force, its step, and its crew (children and lanes)."""
    plan = tickets.approved_plan(ticket)
    if not plan:
        return ["Open work: no plan in force."]
    steps = len(plan.get("steps") or [])
    step = f"step {int(ticket.get('step') or 0) + 1} of {steps}" if steps else "a plan with no steps"
    out = [f"Open work: plan {plan.get('id')} \"{plan.get('title')}\" ({ticket.get('phase')}, {step}; desk id "
           f"{plan.get('plan_id')}). Takeover is not built yet: carry it on with a plan of this session."]
    for name, entry in sorted((ticket.get("crew") or {}).items()):
        out.append(f"- crew {name}: {entry.get('state')} (session {entry.get('sid')})")
    return out


def brief(cons: Sequence[sqlite3.Connection], sid: str, count: int = TURNS, source: str = "") -> str:
    """The brief of one session: what a new session needs to carry on without the user saying it again.

    Args:
        cons: the ledger and the memory.
        sid: the session id.
        count: how many of its last turns typed by the user (1 to export.WINDOW).
        source: where it was read from (the copy), for the head line.

    Returns:
        The brief, as lines.
    """
    turns = turns_of(cons, sid)
    meta = next((r for con in cons for r in con.execute("SELECT model FROM pl_session_meta WHERE sid = ?", (sid,))), None)
    numbers = sorted(turns)
    head = (f"Session {sid} (model {meta[0] if meta else '?'}){source}: {len(numbers)} turns typed by the user are "
            f"held, the last at {when(turns[numbers[-1]]['at']) if numbers else '?'}.")
    lines = [head, "Standing rules in force (follow them; sessions.rule keeps a new one):",
             *rules.lines(rules.standing(cons)), *work_lines(ticket_of(cons, sid)),
             f"Its last {min(count, len(numbers))} turns typed by the user, oldest first, each with my final reply:"]
    for n in numbers[-count:]:
        reply = turns[n]["reply"]
        lines += [f"Turn {n} ({when(turns[n]['at'])}) the user: {cut(turns[n]['text'], CUT)}",
                  f"  my reply: {cut(reply['text'], CUT) if reply else '(no reply kept)'}"]
    if numbers:
        lines.append(f"The user's last request (turn {numbers[-1]}): {cut(turns[numbers[-1]]['text'], CUT)}")
    lines.append(f"One turn whole: run('sessions', 'resume', {{\"sid\": \"{sid}\", \"turn\": <n>}}).")
    return "\n".join(lines)


def whole_turn(cons: Sequence[sqlite3.Connection], sid: str, n: int) -> str:
    """One turn's words and reply, whole as kept.

    Raises:
        ValueError: the turn is not held.
    """
    turn = turns_of(cons, sid).get(int(n))
    if not turn:
        raise ValueError(f"turn {n} of session {sid} is held in neither the ledger nor the memory")
    reply = turn["reply"]["text"] if turn["reply"] else "(no reply kept)"
    return f"Turn {n} ({when(turn['at'])}) the user:\n{turn['text']}\n\nMy final reply:\n{reply}"


def resume(port: PlanStore, sid: str = "", count: int = TURNS, turn: int = 0, name: str = "") -> str:
    """The next move of sessions.resume (the module's flow), or the brief.

    Args:
        port: the ledger port.
        sid: a session to brief, held in the ledger or the memory; "" for the newest other session in the store.
        count: how many of its last turns to give (1 to export.WINDOW).
        turn: one turn to give whole, with sid.
        name: a session's name in the sessions index (its app title, or <title>_child<k>), instead of sid.

    Returns:
        The words for the model.

    Raises:
        ValueError: a bad argument, or a session or turn that is not held.
    """
    if not 1 <= int(count) <= export.WINDOW:
        raise ValueError(f"turns is 1 to {export.WINDOW}")
    if turn and not sid:
        raise ValueError("turn needs sid: the session whose turn it is")
    if name and sid:
        raise ValueError("give name or sid, not both: name is read in the sessions index, sid in the ledger")
    mem = rules.memory(port)
    try:
        if name:
            return _named(port, mem, str(name).strip(), int(count))
        return (_held(port, mem, sid, int(count), int(turn)) if sid else _newest(port, mem, int(count)))
    finally:
        if mem:
            mem.close()


def _held(port: PlanStore, mem: Optional[sqlite3.Connection], sid: str, count: int, turn: int) -> str:
    """The brief (or one turn) of a session the ledger or the memory holds.

    Raises:
        ValueError: neither holds the session, or the turn.
    """
    def look(con: sqlite3.Connection) -> str:
        """Read it on the ledger's connection and the memory."""
        cons = [con] + ([mem] if mem else [])
        if not any(con_.execute("SELECT 1 FROM pl_prompts WHERE sid = ? LIMIT 1", (sid,)).fetchone() for con_ in cons):
            raise ValueError(f"session {sid} is in neither the ledger nor the memory: run sessions.resume with no sid "
                             "to load the newest other session's copy from the store")
        return whole_turn(cons, sid, turn) if turn else brief(cons, sid, count)
    return port.read(look) or ""


def _newest(port: PlanStore, mem: Optional[sqlite3.Connection], count: int) -> str:
    """The flow with no sid: search, download, or the brief of the newest other session."""
    if not store.folder():
        return "No store folder is set (HARNESS_DRIVE_FOLDER), so no other session's copy can be found."
    shown = storeplans.newest_copies(port, int(time.time() * 1000) - FRESH_MS)
    if shown is None:
        return (f"Search the store's newest ledger copies: {search_call()}. The harness keeps what it shows, in order; "
                "then run sessions.resume again.")
    copy = pick(port, shown)
    if not copy:
        return "The store's newest copies are all this session's or a child's: no other session to resume."
    sid = session_of_copy(mem, copy["title"]) if mem else ""
    if not sid:
        fetch.expect(Path(port.path).parent, [{"fileId": copy["id"], "child": "resume", "title": copy["title"]}])
        return (f"The newest other session's copy is {copy['title']}: download_file_content "
                f"{json.dumps({'fileId': copy['id']})}; the hook joins it into the memory; then run sessions.resume "
                "again.")

    def look(con: sqlite3.Connection) -> str:
        """The brief, read on the ledger's connection and the memory."""
        return brief([con, mem], sid, count, f", read from the store's copy {copy['title']}")
    return port.read(look) or ""


def folder_call(folder: str) -> str:
    """The one Drive search of a session's folder: its ledger copies, newest first (storeplans keeps it by folder)."""
    query = {"query": f"'{folder}' in parents and '{store.folder()}' in ancestors and mimeType = '{export.MIME}'",
             "orderBy": "modifiedTime desc", "pageSize": 5, "excludeContentSnippets": True}
    return f"search_files {json.dumps(query)}"


def row_of(rows: list[tuple[str, str]], name: str) -> Optional[tuple[str, str]]:
    """The index row of a name: the same name, else the same in any letter case."""
    return next((r for r in rows if r[0] == name), None) or next((r for r in rows if r[0].lower() == name.lower()),
                                                                 None)


def _named(port: PlanStore, mem: Optional[sqlite3.Connection], name: str, count: int) -> str:
    """The flow with name: the index, the row's folder, its newest copy, the brief (no store-wide search)."""
    if not store.folder():
        return "No store folder is set (HARNESS_DRIVE_FOLDER), so no sessions index can be read."
    step, newest = index.read_move(port)
    if step != "ready":
        return f"{index.words(port, '', step, newest)} Then run sessions.resume {{\"name\": \"{name}\"}} again."
    rows = (index.rows_of(port, newest) or []) if newest else []
    if not newest or not rows:
        return ("The store holds no sessions index yet (sessions.csv), so no session can be found by name: run "
                "sessions.resume with no name for the newest other session.")
    row = row_of(rows, name)
    if not row:
        return (f"No session is named {name} in the sessions index. It names: {', '.join(n for n, _ in rows)}. Ask the "
                "user which one; never guess.")
    shown = storeplans.newest_copies(port, int(time.time() * 1000) - FRESH_MS, row[1])
    if not shown:
        return (f"{row[0]} is the folder {index.LINK.format(row[1])}. List its copies, newest first: "
                f"{folder_call(row[1])}; the harness keeps what it shows; then run sessions.resume again (a folder "
                "that shows no copy holds none yet).")
    copy = shown[0]
    sid = (port.read(lambda con: session_of_copy(con, copy["title"])) or "") or \
        (session_of_copy(mem, copy["title"]) if mem else "")  # the ledger holds the records of its own copies
    if not sid:
        fetch.expect(Path(port.path).parent, [{"fileId": copy["id"], "child": "resume", "title": copy["title"]}])
        return (f"{row[0]}'s newest copy is {copy['title']}: download_file_content {json.dumps({'fileId': copy['id']})}; "
                f"the hook joins it into the memory; then run sessions.resume {{\"name\": \"{row[0]}\"}} again.")

    def look(con: sqlite3.Connection) -> str:
        """The brief, read on the ledger's connection and the memory."""
        return brief([con] + ([mem] if mem else []), sid, count, f", named {row[0]} in the sessions index, read from "
                     f"its copy {copy['title']}")
    return port.read(look) or ""
