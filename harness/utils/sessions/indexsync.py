"""Indexsync (plan 223): with the harness's own upload set up (utils/ledger/auto.py), the session list's moves are done by
the harness with the upload script, not by the model. The script keeps one sessions.csv at the store's top and changes it
in place under its lock (harness/ggdrive/upload.gs), so no new file is added and two sessions writing at once lose no
row.

step runs the moves index.move names, at most STEPS of them, before a hook says a move to the model:
- search, read and check: one read of the list (auto.index_call with no rows);
- write: the rows this session owes (index.owed_rows), merged by the script into the list as it is now.
Each answer is kept as the index code reads a model's: the newest index shown (storeplans.NEWEST, target index), its
rows as read under the file's id (index.READ), and a write as this ledger's write (written:<id>), so read_move, the
plan 220 rules and resume by name work the same. The title stays the model's move (get_session): the harness cannot
reach the platform. A call that fails is kept (FAILED, its move's key): that move is then the model's, as before, and
the script is tried again only for another move."""
from __future__ import annotations

import json
import time
import uuid

from harness.utils.ledger import auto, store, storeplans
from harness.utils.sessions import index
from harness.utils.shapes import PlanStore

FAILED = "sessions.index_auto_failed"  # pl_notes: key the move the script could not make; text why
SCRIPTED = ("search", "read", "write", "check")  # the moves the script makes; the title is the model's
STEPS = 4  # the most script calls one hook makes


def failed(port: PlanStore) -> str:
    """The key of the newest move the script could not make; "" for none."""
    rows = port.rows("SELECT key FROM pl_notes WHERE kind = ? ORDER BY at DESC, rowid DESC LIMIT 1", (FAILED,))
    return str(rows[0]["key"]) if rows else ""


def keep(port: PlanStore, sid: str, fid: str, rows: list[tuple[str, str]], wrote: bool) -> None:
    """Keep the script's answer as the index code reads a model's: the newest index shown, its rows as read, and a
    write as this ledger's.

    Args:
        port: the ledger port.
        sid: the session.
        fid: the sessions.csv file's Drive id; "" when the store holds none.
        rows: the rows the list holds now.
        wrote: the call sent rows (a write), not only read.
    """
    now = int(time.time() * 1000)
    shown = json.dumps([{"id": fid, "title": index.NAME, "parent": store.folder()}] if fid else [])

    def change(con: object, rec: object) -> None:
        """The notes, in one write."""
        store.note(con, storeplans.NEWEST, "index", uuid.uuid4().hex, shown, sid, now)
        if fid:
            store.note(con, index.READ, "index", fid, json.dumps([list(r) for r in rows]), sid, now)
        if fid and wrote:
            store.note(con, storeplans.NEWEST, "index", index.WROTE + fid, shown, sid, now)
    port.write(change)


def step(port: PlanStore, sid: str) -> None:
    """Make, with the script, the session list's moves this session owes, until a move is the model's (the title, or one
    the script failed) or none is owed.

    Args:
        port: the ledger port.
        sid: the session.
    """
    if not sid or not store.folder() or not auto.configured():
        return
    for _ in range(STEPS):
        key, kind, _ = index.move(port, sid)
        if kind not in SCRIPTED or key == failed(port):
            return
        sent = index.owed_rows(port, sid) if kind == "write" else []
        try:
            fid, rows = auto.index_call(sent)
        except auto.AutoError as e:
            port.write(lambda con, rec: store.note(con, FAILED, "index", key, str(e)[:200], sid,
                                                   int(time.time() * 1000)))
            return
        keep(port, sid, fid, rows, bool(sent))
