"""Synced: a delegated plan is done only when every child that ended has its database in the store (the user's rule of
2026-11-16; docs/05b-orchestra-cloud.md). Harness code cannot call Google Drive; the hook can read Drive's own answer.
So the parent's model searches the store folder, and seen() reads the answer of that search (not the model's words):
each child copy, "child-<why>-<UTC date>-<time>-<number>.db.xz (or .db.gz, older)" (utils/ledger/layout.short_name), is kept on the crew
entry of the child whose folder holds it (layout.run_path; the folder's id as the hook kept it). That folder is the
child's own, so the folder tells whose copy it is. A copy older than the child's handback does not count; the name
says the minute, so a minute of slack.

missing() names who is not synced yet; a child whose session is gone and can never upload passes only with the user's
"Allow" in the form waiver_question() gives (waiver_accepts keeps it, per plan and child)."""
from __future__ import annotations

import calendar
import hashlib
import json
import re
import sqlite3
import time
from typing import TYPE_CHECKING, Any, Iterator, Optional

from harness.utils.ledger import layout, store
from harness.utils.ledger.store import folder_entries
from harness.utils.plan import tickets
from harness.utils.shapes import PlanStore, Ticket

if TYPE_CHECKING:
    from harness.utils.ledger.recorder import Recorder

COPY = re.compile(r"^child-[a-z-]+-(?P<stamp>\d{4}-\d\d-\d\d-\d{4})-(?P<n>\d+)\.db\.(?:xz|gz)$")  # layout.short_name
SLACK_MS = 60 * 1000  # a copy's name says the minute: one minute of slack against the handback
STOP_WAIT_MS = 10 * 60 * 1000  # after a stop order, how long the close waits for the stop copy (plan 179)
STOP_COPY = "child-stop-"  # the name of the copy a child exports at its stop order (layout.short_name)
WAIVER = re.compile(r"^Close plan (?P<draft>pd-[a-z0-9-]+) without the database of (?P<name>[a-z0-9-]+) "
                    r"\[(?P<code>w[0-9a-f]{12})\]\?$")
ENDED_HERE = ("accepted", "forgotten", "released", "removed")
OK_LABEL = "Allow"


def files_in(answer: Any) -> Iterator[tuple[str, str, str]]:
    """The (id, name, parent folder id) of each file a Drive tool's answer holds, at any depth (a JSON text is read).

    Args:
        answer: the tool's response (a dict, a list, or text).

    Yields:
        (file id, file name, its parentId or first parent; "" when the answer names none) triples.
    """
    for entry in folder_entries(answer):
        parents = entry.get("parents")
        parent = entry.get("parentId") or (parents[0] if isinstance(parents, list) and parents else "")
        yield str(entry["id"]), str(entry.get("title") or entry.get("name")), str(parent or "")


def stamp_ms(stamp: str) -> int:
    """A copy's UTC time stamp (2026-11-16-0958, layout.short_name) in ms.

    Args:
        stamp: the stamp of a copy's name.

    Returns:
        Milliseconds since the epoch.
    """
    return calendar.timegm(time.strptime(stamp, "%Y-%m-%d-%H%M")) * 1000


def rank(copy: dict[str, Any]) -> tuple[int, int]:
    """How new a child copy is: its name's minute, then its copy number (the child ledger counts its copies, so the
    stop copy of the handback's minute is the newer one; plan 177 kept the handback copy of such a pair).

    Args:
        copy: a kept or seen copy {fileId, title, at, n}; an older kept one has no n.

    Returns:
        (its minute in ms, its number), -1 for what it lacks.
    """
    return int(copy.get("at", -1)), int(copy.get("n", -1))


def child_folders(port: PlanStore, ticket: Ticket) -> dict[str, str]:
    """{Drive id of a child's folder: the child's name} for each child whose whole folder path the hook kept.

    Args:
        port: the ledger port.
        ticket: the parent's ticket.

    Returns:
        The map; {} when no folder is known yet.
    """
    out = {}
    for card in (ticket.get("plan") or {}).get("children", []):
        path = layout.run_path(tickets.numbered(ticket) or {}, card["name"])
        found, known = layout.held_path(port, path) if path else ("", 0)
        if path and known == len(path):
            out[found] = card["name"]
    return out


def seen(port: PlanStore, event: Any) -> list[str]:
    """Keep each child copy that a Drive tool's answer shows in a child's folder of this session's delegated plan, on
    that child's crew entry (the newest by rank: its minute, then its number). The answer is Drive's, read by the hook.

    Args:
        port: the ledger port.
        event: a PostToolUse hook call of an MCP tool.

    Returns:
        One note per child newly seen in the store.
    """
    if not str(event.tool or "").startswith("mcp__"):
        return []
    text = event.response if isinstance(event.response, str) else json.dumps(event.response, ensure_ascii=False)
    if "child-" not in (text or ""):
        return []
    ticket = port.ticket(event.session) if event.session else None
    if not ticket or not (ticket.get("plan") or {}).get("children") or not ticket.get("crew"):
        return []
    folders = child_folders(port, ticket)
    asked = layout.PARENT_ASKED.search(json.dumps(event.input or {}, ensure_ascii=False))
    found = {}
    for file_id, name, parent in files_in(event.response):
        m = COPY.match(name)
        child = folders.get(parent or (asked.group(1) if asked else "")) if m else None
        if child and child in ticket["crew"]:
            copy = {"fileId": file_id, "title": name, "at": stamp_ms(m["stamp"]), "n": int(m["n"])}
            if rank(copy) > rank(found.get(child, {})):
                found[child] = copy

    def keep(con: sqlite3.Connection, rec: Recorder) -> list[str]:
        fresh, notes = tickets.latest(con, event.session), []
        crew = dict(fresh.get("crew") or {})
        for name, copy in found.items():
            if rank(copy) > rank(crew[name].get("stored") or {}):
                crew[name] = {**crew[name], "stored": copy}
                notes.append(f"Verified in the store: {name}'s database {copy['title']} (Drive file {copy['fileId']}).")
        tickets.save(con, {**fresh, "crew": crew})
        return notes
    notes = port.write(keep) if found else []
    if notes:  # the autopilot: the last copy seen closes the plan (land imports this module, so it is read here)
        from harness.utils.orchestra import land
        notes += land.close_when_done(port, event.session, store.folder(), event.cwd or "")
    return notes


def code_of(draft: str, name: str) -> str:
    """The code of the waiver of one child of one plan.

    Args:
        draft: the plan's desk id.
        name: the child's name.

    Returns:
        "w" and 12 hex characters.
    """
    return "w" + hashlib.sha256(json.dumps([draft, name]).encode("utf-8")).hexdigest()[:12]


def waiver_question(draft: str, name: str) -> dict[str, Any]:
    """The form that lets a plan be done without a child's database: only for a child that can never upload.

    Args:
        draft: the plan's desk id.
        name: the child's name.

    Returns:
        One AskUserQuestion question.
    """
    return {"question": f"Close plan {draft} without the database of {name} [{code_of(draft, name)}]?",
            "header": "No database", "multiSelect": False,
            "options": [{"label": OK_LABEL, "description": f"{name}'s session cannot upload; close the plan without it"},
                        {"label": "Deny", "description": "keep the plan open until its database is in the store"}]}


def waiver_accepts(port: PlanStore, answers: dict[str, str]) -> list[str]:
    """Keep the user's Allow to a waiver form; the notes for the model.

    Args:
        port: the harness ledger.
        answers: {form question: the label the user chose}.

    Returns:
        One note per waiver allowed.
    """
    notes = []
    for q, label in (answers or {}).items():
        m = WAIVER.match(str(q))
        if not m or str(label).strip() != OK_LABEL:
            continue
        port.write(lambda con, rec, code=m["code"]: con.execute(
            "INSERT OR REPLACE INTO pl_asks (sid, key, at, used) VALUES ('', ?, ?, 0)", (code, int(time.time() * 1000))))
        notes.append(f"GATE: the user allowed plan {m['draft']} to close without the database of {m['name']}.")
    return notes


def stopped_at(port: PlanStore, sid: str, name: str) -> int:
    """When the parent's last stop order to a child was sent (its order.sent note, utils/orchestra/orders.record), in
    ms; 0 when none was."""
    rows = port.rows("SELECT text, at FROM pl_notes WHERE kind = 'order.sent' AND target = ? AND sid = ?", (name, sid))
    return max([int(r["at"] or 0) for r in rows if json.loads(r["text"] or "{}").get("kind") == "stop"] or [0])


def synced(port: PlanStore, ticket: Ticket, name: str, now_ms: int = 0) -> Optional[str]:
    """Why a child of the plan is not synced, or None when it is (its copy is in the store, not older than its
    handback) or the user waived it. After a stop order only its stop copy (child-stop-...) syncs it, until
    STOP_WAIT_MS after the stop; then its handback copy is enough again (plan 179: the autopilot closed on the handback
    copy and the stop copy never joined the memory).

    Args:
        port: the ledger port.
        ticket: the parent's ticket.
        name: the child's name.
        now_ms: now, in ms (0: the clock).

    Returns:
        "no copy found", "its newest copy is older than its handback", "its stop copy is not in the store yet", or None.
    """
    entry = (ticket.get("crew") or {}).get(name, {})
    stored, handed = entry.get("stored") or {}, int((entry.get("receipt") or {}).get("at") or 0)
    stop = stopped_at(port, str(ticket.get("sid") or ""), name)
    waiting = stop and (now_ms or int(time.time() * 1000)) < stop + STOP_WAIT_MS
    if stored and stored.get("at", 0) >= handed - SLACK_MS and not (
            waiting and not str(stored.get("title") or "").startswith(STOP_COPY)):
        return None
    if port.rows("SELECT 1 AS x FROM pl_asks WHERE sid = '' AND key = ?", (code_of(ticket["draft"], name),)):
        return None
    if stored and stored.get("at", 0) >= handed - SLACK_MS:
        return "its stop copy is not in the store yet"
    return "its newest copy is older than its handback" if stored else "no copy found"


def missing(port: PlanStore, ticket: Ticket) -> list[tuple[str, str]]:
    """The children that ended and are not synced: (name, why).

    Args:
        port: the ledger port.
        ticket: the parent's ticket.

    Returns:
        Their names and why, in the plan's order.
    """
    out = []
    for card in ticket["plan"].get("children", []):
        entry = (ticket.get("crew") or {}).get(card["name"], {})
        if entry.get("state") in ENDED_HERE and "~" not in str(entry.get("sid") or ""):  # a lane has no copy (plan 195)
            why = synced(port, ticket, card["name"])
            if why:
                out.append((card["name"], why))
    return out


def find_words(port: PlanStore, sid: str, ticket: Ticket, gaps: list[tuple[str, str]]) -> str:
    """The short Drive calls that find the store folder of each child not synced whose folder no Drive answer showed
    yet, so the copy search can tell whose a copy is. Each level is said as layout.path_words says it; the harness
    keeps each folder Drive answers (layout.placed) and says the next level.

    Args:
        port: the ledger port.
        sid: the parent's session.
        ticket: the parent's ticket.
        gaps: (name, why) of each child not synced.

    Returns:
        The words for the model; "" when every such child's folder is known.
    """
    known, said, lines, first = set(child_folders(port, ticket).values()), set(), [], True
    for name, _ in gaps:
        path = layout.run_path(tickets.numbered(ticket) or {}, name)
        if not path or name in known:
            continue
        words, _ = layout.path_words(port, sid, path, last_only=not first)
        first = False
        if words and words not in said:
            said.add(words)
            lines.append(words)
    return "\n".join(lines)


def ask_text(ticket: Ticket, folder: str, gaps: list[tuple[str, str]], db: str = "", find: str = "") -> str:
    """What the parent does for the children not synced: find their folders (find, when a folder is not known yet),
    search the store for child copies (each is in its child's folder of the project tree; the hook reads the answer
    and tells whose by the folder), search again later, or ask the user's waiver for a child that did not upload (no
    message reaches a child).

    Args:
        ticket: the parent's ticket.
        folder: the store's Drive folder id.
        gaps: (name, why) of each child not synced.
        db: kept for the callers; unused (there is no db folder).
        find: the folder calls of find_words; "" when every folder is known.

    Returns:
        The text for the model.
    """
    draft, crew = ticket["draft"], ticket.get("crew") or {}
    lines = [f"Not synced yet: {', '.join(f'{n} ({w})' for n, w in gaps)}. The plan is done only when each child's "
             "database is in the store."]
    if find:
        lines.append(find)
    lines.append(f"1. Search the store with your Google Drive tool: search_files with the query: title contains "
                 f"'child-' and '{folder}' in ancestors. The harness reads Drive's answer itself (each copy's folder "
                 "says whose it is); then run the same action again.")
    for name, _ in gaps:
        lines.append(f"2. A child saves its ledger at its handback, and nothing reaches it afterwards (parent and child "
                     f"talk only through its branch): if {name} has no copy, search again a little later.")
        lines.append(f"3. If {name} still has no copy (its session {crew[name].get('sid')} did not upload): ask the user "
                     f"exactly {json.dumps({'questions': [waiver_question(draft, name)]}, ensure_ascii=False)}")
    return "\n".join(lines)
