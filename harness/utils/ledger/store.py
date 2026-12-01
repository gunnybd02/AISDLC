"""Store: what a ledger knows of its copies outside the machine (a Google Drive folder; export.py makes a copy). It is
kept as rows of pl_notes, so the schema stays the pinned one and every copy carries its own story:

  store.ledger    key = the ledger's id, given once: a ledger that starts again on a new machine is another ledger
  store.export    key = the copy's number, target = its long name, text = who and when (ledger, seq, session, reason,
                  at, commit, repo, branch, harness, mark, name: its short Drive name); written before the copy is made
  store.uploaded  key = the copy's number, target = its Drive name, text = its Drive file's id (a create_file answer)
  store.asked     key = the mark a turn was held for, so a turn is held once for the same work
  store.folder    target = a folder's name, key = its parent's Drive id, text = its own Drive id; written when the
                  hook sees a Drive answer show it: a level of a project, plan or child path (layout.py, with its
                  store.path rows); the old db and tickets folders take no new file
  store.working   key = a session, text = its working folder, where copies and tickets are written (places.py)
  store.ticket    target = a ticket file's name, key = its sha256 (utils/orchestra/issues.py); store.ticket_uploaded
                  its Drive id, when the hook sees create_file answer with it

The mark counts what must not be lost: commits, plan events (approved, delivered, dropped), pushes and merge requests,
and the turns the user typed (plan 212: a talk-only turn reaches the store too). Work is unsaved while the mark is
ahead of the newest copy's; an older copy's shorter mark reads as 0 for a count it lacks. Small rows wait for a copy.
The folder's id is the environment variable HARNESS_DRIVE_FOLDER: never in the tree."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from typing import TYPE_CHECKING, Callable, Optional

from harness.utils.ledger import places
from harness.utils.ledger.db import pinned
from harness.utils.shapes import PlanStore, SavedCopy, StoreRecord

if TYPE_CHECKING:
    from harness.utils.contracts import Event
    from harness.utils.ledger.recorder import Recorder

ENV = "HARNESS_DRIVE_FOLDER"
REASONS = ("manual", "push", "plan-close", "turn-end", "handback", "stop")  # stop: a child's copy at the stop order
TAG = re.compile(r"^orch\.pd-[a-z0-9-]{1,40}\.[a-z0-9][a-z0-9-]{0,39}$")  # the plan marker of an orchestra copy
LEDGER, EXPORT, UPLOADED, ASKED = "store.ledger", "store.export", "store.uploaded", "store.asked"
COUNTED = (("commit", "SELECT COUNT(*) AS n FROM rec_commits"),
           ("plan event", "SELECT COUNT(*) AS n FROM pl_plan_events WHERE event IN ('approved', 'delivered', 'dropped')"),
           ("push or merge request", "SELECT COUNT(*) AS n FROM pl_git_audit"),
           ("user turn", "SELECT COUNT(*) AS n FROM pl_prompts WHERE from_peer = 0"))  # not a peer's or a notice
NEWEST = "SELECT key, target, text, at FROM pl_notes WHERE kind = ? ORDER BY at DESC, rowid DESC LIMIT 1"
FILE_ID = re.compile(r'\\*"id\\*"\s*:\s*\\*"([A-Za-z0-9_-]{10,})')
FILE_SIZE = re.compile(r'\\*"fileSize\\*"\s*:\s*\\*"?(\d+)')  # the bytes Drive holds of the file, when its answer says
COPY_FOLDER = ".harness-export"  # the working folder's folder of the copies to upload (export.py)
NAMED_FILE = re.compile(r"^sha256:[0-9a-f]{64}:(.+)$", re.DOTALL)  # a create_file call's base64Content: the file's path
FOLDER, FOLDER_MIME = "store.folder", "application/vnd.google-apps.folder"  # a folder of the project tree (layout.py)
TICKET, TICKET_UP = "store.ticket", "store.ticket_uploaded"  # a ticket file made (key: its sha256), and uploaded


def folder() -> str:
    """The store's Drive folder id, from the environment.

    Returns:
        HARNESS_DRIVE_FOLDER without spaces around it, "" when it is not set.
    """
    return os.environ.get(ENV, "").strip()


def session_part(sid: Optional[str]) -> str:
    """The session id as a part of a copy's file name.

    Args:
        sid: the Claude Code session id, or None.

    Returns:
        The id with every character but letters, digits and "-" made "-", trimmed; "nosession" when nothing is left.
    """
    return re.sub(r"[^A-Za-z0-9-]", "-", str(sid or "")).strip("-") or "nosession"


def note(con: sqlite3.Connection, kind: str, target: str, key: str | int, text: str, sid: Optional[str],
         at: int) -> None:
    """Insert one row of pl_notes (a store row) with a new uid and no why.

    Args:
        con: the connection of the transaction.
        kind: the row's kind (LEDGER, EXPORT, UPLOADED or ASKED).
        target: what the row is about (a file name, "ledger", "turn").
        key: the row's key (the ledger's id, a copy's number, a mark as JSON); kept as text.
        text: the row's text (a record as JSON, a Drive file id, "").
        sid: the Claude Code session id, or None.
        at: the time in ms.
    """
    con.execute("INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES (?, ?, ?, ?, ?, '', ?, ?)",
                (uuid.uuid4().hex, kind, target, str(key), text, str(sid or ""), at))


def mark_of(con: sqlite3.Connection) -> list[int]:
    """The mark of the ledger, read on a connection.

    Args:
        con: an open connection to the ledger.

    Returns:
        [commits, plan events, pushes and merge requests, user turns], in the order of COUNTED.
    """
    return [con.execute(sql).fetchone()[0] for _, sql in COUNTED]


def mark(port: PlanStore) -> list[int]:
    """The mark of the ledger, read through the port.

    Args:
        port: the harness ledger (plans, tickets, audit rows).

    Returns:
        [commits, plan events, pushes and merge requests, user turns], in the order of COUNTED; zeros with no ledger.
    """
    return [(port.rows(sql) or [{"n": 0}])[0]["n"] for _, sql in COUNTED]


def begin(port: PlanStore, sid: str, reason: str, where: Optional[dict[str, str]] = None,
          now: Optional[float] = None, tag: str = "", name: Optional[Callable[[int, int], str]] = None) -> StoreRecord:
    """Keep the record of a new copy (and the ledger's id, the first time) and answer it: {ledger, seq, title, ...}.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id that asks for the copy.
        reason: why the copy is made, one of REASONS.
        where: {repo, branch} the copy is asked from, added to the record; None or {} outside a repository.
        now: the time in seconds since the epoch; None for the clock.
        tag: the plan marker of a session of an orchestra run, "orch.<plan id>.<child name or parent>"
            (utils/orchestra/crew.store_tag); it goes in the title before the commit, so one Drive search lists
            every copy of a run; "" for none (a tag of another shape is left out).
        name: name(seq, at ms) -> the copy's short Drive name (layout.short_name), kept as the record's name; None
            keeps none.

    Returns:
        The record kept in pl_notes (StoreRecord): its title is the copy's file name.
    """
    seconds = time.time() if now is None else now
    at, stamp = int(seconds * 1000), time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(seconds))

    def change(con: sqlite3.Connection, rec: Recorder) -> StoreRecord:
        row = con.execute("SELECT key FROM pl_notes WHERE kind = ? ORDER BY at, rowid LIMIT 1", (LEDGER,)).fetchone()
        ledger = row[0] if row else uuid.uuid4().hex[:12]
        if not row:
            note(con, LEDGER, "ledger", ledger, "", sid, at)
        seq = 1 + con.execute("SELECT COUNT(*) FROM pl_notes WHERE kind = ?", (EXPORT,)).fetchone()[0]
        last = con.execute("SELECT commit_sha FROM rec_commits ORDER BY at DESC, rowid DESC LIMIT 1").fetchone()
        commit = str(last[0])[:7] if last and last[0] else "nocommit"
        schema = f"s{pinned()[:8]}"
        plan = tag if TAG.match(tag or "") else ""
        title = (f"{session_part(sid)}__{ledger[:6]}-{seq:03d}__{stamp}__{reason}__{plan + '__' if plan else ''}"
                 f"{commit}__{schema}.db")
        record = {"ledger": ledger, "seq": seq, "title": title, "session": str(sid or ""), "reason": reason, "at": at,
                  "commit": commit, "schema": schema, "mark": mark_of(con), **({"plan": plan} if plan else {}),
                  **({"name": name(seq, at)} if name else {}), **(where or {})}
        note(con, EXPORT, title, seq, json.dumps(record, sort_keys=True), sid, at)
        return record
    return port.write(change)


def saved(port: PlanStore) -> Optional[SavedCopy]:
    """{seq, title, file_id, mark, at} of the newest copy the store holds, or None.

    Args:
        port: the harness ledger (plans, tickets, audit rows).

    Returns:
        The newest uploaded copy (SavedCopy), its mark from its export record (zeros when lost); None when none is.
    """
    for row in port.rows(NEWEST, (UPLOADED,)):
        made = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at DESC, rowid DESC LIMIT 1",
                         (EXPORT, row["key"]))
        record = json.loads(made[0]["text"]) if made else {}
        return {"seq": int(row["key"]), "title": row["target"], "file_id": row["text"], "at": row["at"],
                "mark": record.get("mark") or [0] * len(COUNTED)}
    return None


def unsaved(port: PlanStore) -> list[str]:
    """What the store does not hold yet, in words: ['2 commit(s)', '1 plan event(s)']; [] when nothing waits.

    Args:
        port: the harness ledger (plans, tickets, audit rows).

    Returns:
        One "<n> <name>(s)" per count of the mark that is ahead of the newest saved copy's.
    """
    held = list((saved(port) or {}).get("mark") or []) + [0] * len(COUNTED)  # an older copy's mark is shorter
    return [f"{now - then} {name}(s)" for (name, _), now, then in zip(COUNTED, mark(port), held) if now > then]


def owed(port: PlanStore) -> list[str]:
    """What a turn's end is held for: the unsaved work, unless a turn was already held for exactly this work.

    Args:
        port: the harness ledger (plans, tickets, audit rows).

    Returns:
        The words of unsaved(), or [] when nothing waits or the newest store.asked row holds the mark of now.
    """
    words, asked = unsaved(port), port.rows(NEWEST, (ASKED,))
    return [] if not words or (asked and asked[0]["key"] == json.dumps(mark(port))) else words


def asked(port: PlanStore, sid: str) -> None:
    """A turn was held for the work the ledger holds now: keep a store.asked row with the mark of now.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id whose turn was held.
    """
    key = json.dumps(mark(port))
    port.write(lambda con, rec: note(con, ASKED, "turn", key, "", sid, int(time.time() * 1000)))


def uploaded(port: PlanStore, event: Event) -> list[str]:
    """Keep that the store holds a copy, when an MCP tool's create_file answered with a file of a copy's long name or
    its short Drive name (the record's name); the note for the model. Anything else (another file, an answer without the file) keeps nothing. The server is not
    told by its name: Claude Code names a connector's tools by its name (mcp__Google_Drive__create_file) or by an id
    (mcp__caaed075-...__create_file); a copy's name is its own, so the name of the file is what tells.
    When Drive's answer gives the file's fileSize, it must equal the size of the file the call names (local_size),
    wherever it was exported; otherwise nothing is kept and the note names both sizes and says to export again. An
    answer with no fileSize, or a local size that cannot be known, is kept as before.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        event: the PostToolUse hook call; its tool, input (title, base64Content), cwd, and response are read.

    Returns:
        ["The store holds copy <seq> of this ledger: <title>."] when the answer holds a copy's file of the local
        size; the note on a size that differs; else [].
    """
    parts = str(event.tool or "").split("__")
    if len(parts) < 3 or parts[0] != "mcp" or parts[-1] != "create_file":
        return []
    title = str((event.input or {}).get("title") or "")
    name = title[:-3] if title.endswith((".db.gz", ".db.xz")) else title  # a gzipped copy (export.py) is the copy of its name
    made = port.rows("SELECT key FROM pl_notes WHERE kind = ? AND target = ?", (EXPORT, name)) if title else []
    made = made or (port.rows("SELECT key FROM pl_notes WHERE kind = ? AND text LIKE ? ESCAPE '!' ORDER BY at DESC",
                              (EXPORT, '%"name": ' + re.sub(r"([!%_])", r"!\1", json.dumps(title)) + "%"))
                    if title else [])
    answer = event.response if isinstance(event.response, str) else json.dumps(event.response, ensure_ascii=False)
    found = FILE_ID.search(answer or "")
    if not found or not re.search(r'\\*"title\\*"\s*:\s*\\*"' + re.escape(title), answer or ""):
        return []
    if not made:
        return ticket_uploaded(port, event, title, found.group(1))
    seq = made[0]["key"]
    sized = FILE_SIZE.search(answer or "")
    local = local_size(event) if sized else None
    if sized and local is not None and int(sized.group(1)) != local:
        return [f"Drive holds {int(sized.group(1))} bytes of {title}, but the local copy is {local} bytes: the store "
                "does not hold it. Export again and upload it again."]
    if not port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND key = ?", (UPLOADED, seq)):
        port.write(lambda con, rec: note(con, UPLOADED, title, seq, found.group(1), event.session,
                                         int(time.time() * 1000)))
    return [f"The store holds copy {seq} of this ledger: {title}."]


def local_size(event: Event) -> Optional[int]:
    """The size in bytes of the file the upload call names: the path of its sha256 reference (a relative path is under
    the working folder, wherever the copy was exported), or the decoded length of its inline base64.

    Args:
        event: the PostToolUse hook call; its input base64Content and cwd are read.

    Returns:
        The size; None when the call names no file, the named file is not there, or the content is not base64.
    """
    given = str((event.input or {}).get("base64Content") or "")
    named = NAMED_FILE.match(given)
    if named:
        path = os.path.join(event.cwd or "", named.group(1))  # an absolute path is kept as it is
        return os.path.getsize(path) if os.path.isfile(path) else None
    if not given.strip():
        return None
    try:
        return len(base64.b64decode(given, validate=True))
    except ValueError:
        return None


def keep_ticket(port: PlanStore, sid: str, title: str, sha256: str, path: str) -> None:
    """Keep that the harness made a ticket file, so the hook knows its upload.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the session that made it.
        title: its file name.
        sha256: the hash of its bytes.
        path: where it is on this machine.
    """
    port.write(lambda con, rec: note(con, TICKET, title, sha256, path, sid, int(time.time() * 1000)))


def ticket_uploaded(port: PlanStore, event: Event, title: str, file_id: str) -> list[str]:
    """Keep that the store holds a ticket file the harness made, when Drive answered its create_file with it. A ticket
    is ticket.csv in its child's folder: the file's sha256 tells which, read from the call's base64Content reference
    (sha256:<hash>:<path>), or hashed from its content when the hook is given the content already filled in.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        event: the PostToolUse hook call.
        title: the file name the call gave.
        file_id: the Drive id in the answer.

    Returns:
        ["The store holds the ticket file <its local name>."] when it is a ticket file the harness made; else [].
    """
    sha = content_sha(str((event.input or {}).get("base64Content") or ""))
    rows = port.rows("SELECT target FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at DESC LIMIT 1",
                     (TICKET, sha)) if sha else []
    rows = rows or port.rows("SELECT target FROM pl_notes WHERE kind = ? AND target = ?", (TICKET, title))
    if not rows:
        return []
    name = rows[0]["target"]
    if not ticket_held(port, name):
        port.write(lambda con, rec: note(con, TICKET_UP, name, file_id, file_id, event.session,
                                         int(time.time() * 1000)))
    return [f"The store holds the ticket file {name} as {title} (Drive file {file_id})."]


def content_sha(given: str) -> str:
    """The sha256 of the file a create_file call uploads.

    Args:
        given: the call's base64Content: a reference (sha256:<hash>:<path>) or the content itself, in base64.

    Returns:
        The reference's hash, else the hash of the decoded content; "" when there is none or it is not base64.
    """
    ref = re.match(r"sha256:([0-9a-f]{64}):", given)
    if ref:
        return ref.group(1)
    try:
        return hashlib.sha256(base64.b64decode(given, validate=True)).hexdigest() if given.strip() else ""
    except ValueError:
        return ""


def ticket_held(port: PlanStore, title: str) -> str:
    """The Drive id of an uploaded ticket file.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        title: its file name.

    Returns:
        The id; "" when the store does not hold it yet.
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND target = ? ORDER BY at DESC LIMIT 1", (TICKET_UP, title))
    return rows[0]["text"] if rows else ""


def folder_entries(answer: object) -> list[dict[str, object]]:
    """Each object of a Drive answer that has an id and a title (or name), at any depth; a JSON text is read.

    Args:
        answer: the tool's response.

    Returns:
        The objects, in order.
    """
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            return []
    out = []
    if isinstance(answer, dict):
        if isinstance(answer.get("id"), str) and isinstance(answer.get("title") or answer.get("name"), str):
            out.append(answer)
        for value in answer.values():
            out += folder_entries(value)
    elif isinstance(answer, list):
        for value in answer:
            out += folder_entries(value)
    return out


def status(port: PlanStore) -> str:
    """The store as the ledger knows it, a line each: the folder, the ledger, the newest copy, what waits.

    Args:
        port: the harness ledger (plans, tickets, audit rows).

    Returns:
        Six lines of text for the model.
    """
    ledger = port.rows("SELECT key FROM pl_notes WHERE kind = ? ORDER BY at, rowid LIMIT 1", (LEDGER,))
    made, held, waits = port.rows(NEWEST, (EXPORT,)), saved(port), unsaved(port)
    return "\n".join([
        f"Store folder: {'set' if folder() else 'not set (' + ENV + ')'}.",
        f"Ledger: {ledger[0]['key'] if ledger else 'no copy made yet'}.",
        f"Newest copy made: {made[0]['key'] + ' - ' + made[0]['target'] if made else 'none'}.",
        f"Newest copy in the store: {str(held['seq']) + ' - ' + held['title'] + ' (Drive file ' + held['file_id'] + ')' if held else 'none'}.",
        f"Not in the store yet: {', '.join(waits) if waits else 'nothing'}.",
        f"Working folder used: {places.latest(port)}."])
