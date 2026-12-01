"""Index (plan 214): sessions.csv, the store's table of sessions, two columns, as the user asked:

  session,address
  AHN,https://drive.google.com/drive/folders/<the session's own folder>
  AHN_child1,https://drive.google.com/drive/folders/<its first child's subtask folder>

A row is named by the session's app title (names.name; children <title>_child<k> in the order they started) and points
at the folder that holds its copies (layout.scope_path), so a later session told the name loads its newest copy with no
search of the whole store. Drive cannot change a file's content, and the store only grows: each change adds a new
sessions.csv at the store's top; the newest counts. A session reads the newest one before it writes, so it keeps the
rows other sessions wrote.

Harness code cannot call Drive. The moves (move) are said by the hook after each Drive or get_session answer (seen),
and at a turn's end the hold names the next one once (owed, held): the title (get_session), the index search, its
download (fetch reads it: caught), then the create call of the merged index (a fill tag). A child session and a lane
write no row: a child's row is its parent's to write.

Two sessions that read the same index and each add a new one leave the newest without the other's rows, and Drive
gives no lock. So each session keeps its own rows (plan 220): from WAIT_MS after its own write it looks once at the
newest index (check: one search, said with the next Drive answer; a turn's end is held for it only from HOLD_MS on);
an index of another session it has not read is read, and move then adds the rows that index lacks. A row this ledger
wrote is not written again while its name is still in the index: when another session of the same title took the name,
the newest keeps it, and the two never write in turns.

With the harness's own upload set up (plan 223), the moves but the title are made by the harness with the upload
script, which keeps one sessions.csv in place (utils/sessions/indexsync.py): seen, owed and held let it step first,
and say to the model only what is left."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from harness.utils.forge import fill
from harness.utils.ledger import copies, fetch, layout, places, store, storeplans
from harness.utils.ledger.db import Ledger
from harness.utils.plan import tickets
from harness.utils.sessions import names
from harness.utils.shapes import PlanStore

NAME, HEAD = storeplans.INDEX_NAME, "session,address"
LINK = "https://drive.google.com/drive/folders/{}"
FOLDER_ID = re.compile(r"/folders/([A-Za-z0-9_-]{10,})|^([A-Za-z0-9_-]{10,})$")
READ, SAID, ASKED = "sessions.index_read", "sessions.index_said", "sessions.index_asked"
FRESH_MS = 10 * 60 * 1000  # an index search older than this is made again before a write
WAIT_MS = 2 * 60 * 1000  # after its own write a session checks the newest index once, this much later (plan 220)
HOLD_MS = 30 * 60 * 1000  # the check is said with a Drive answer; only this long after the write does it hold a turn
WROTE = "written:"  # the key of the newest-search note a write leaves (written): written:<the new file's id>
TOOLS = ("__search_files", "__download_file_content", "__create_file", "__get_session")


def is_lane(sid: str) -> bool:
    """Whether a session id is a lane's key, <parent>~<name> (utils/orchestra/lanes.key; the sessions layer imports no
    orchestra module)."""
    return "~" in str(sid or "")


def parse(text: Any) -> list[tuple[str, str]]:
    """The rows of a sessions.csv: (name, folder id), in order; the head and lines with no folder are left out."""
    rows = []
    for line in str(text or "").splitlines():
        name, _, address = line.partition(",")
        found = FOLDER_ID.search(address.strip())
        if name.strip() and name.strip().lower() != "session" and found:
            rows.append((name.strip(), found.group(1) or found.group(2)))
    return rows


def render(rows: list[tuple[str, str]]) -> str:
    """A sessions.csv's text: the head, then one row per (name, folder id), its address a Drive link."""
    return "\n".join([HEAD] + [f"{n},{LINK.format(f)}" for n, f in rows]) + "\n"


def merge(old: list[tuple[str, str]], new: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Every name once, in the order first seen; a name's newest address wins."""
    held = dict(old)
    held.update(dict(new))
    return list(held.items())


def child_paths(port: PlanStore, sid: str) -> list[list[str]]:
    """The subtask folders of the children this session started, oldest first (lanes have none).

    Args:
        port: the ledger port.
        sid: the session.

    Returns:
        Each child's folder path (layout.run_path), once.
    """
    seen: dict[tuple[Any, str], tuple[int, list[str]]] = {}
    for row in port.rows("SELECT body FROM pl_tickets WHERE sid = ? ORDER BY seq", (sid,)):
        body = json.loads(row["body"] or "{}")
        plan = tickets.numbered(body) or {}
        for name, entry in (body.get("crew") or {}).items():
            path = layout.run_path(plan, name)
            if path and not is_lane(str((entry or {}).get("sid") or "")) and (plan.get("id"), name) not in seen:
                seen[(plan.get("id"), name)] = (int((entry or {}).get("at") or 0), path)
    return [path for _, path in sorted(seen.values(), key=lambda v: v[0])]


def wanted(port: PlanStore, sid: str) -> list[tuple[str, str]]:
    """The rows this session owes the index: its own folder, then its children's, each once its folder's id is known.

    Args:
        port: the ledger port.
        sid: the session.

    Returns:
        [(name, folder id)]; [] while its own folder is not made yet.
    """
    working = places.working(port, sid)
    repo = copies.where(working).get("repo", "") if working else ""
    own = layout.scope_path(None, "turn-end", repo, sid)[1]
    fid, known = layout.held_path(port, own)
    if not fid or known < len(own):
        return []
    me, rows = names.name(port, sid), []
    rows.append((me, fid))
    for k, path in enumerate(child_paths(port, sid), 1):
        cid, held = layout.held_path(port, path)
        if cid and held == len(path):
            rows.append((f"{me}_child{k}", cid))
    return rows


def rows_of(port: PlanStore, file_id: str = "") -> Optional[list[tuple[str, str]]]:
    """The rows of an index read (or written) here: of that file, else of the newest one; None when none was."""
    sql = "SELECT text FROM pl_notes WHERE kind = ?" + (" AND key = ?" if file_id else "") + \
          " ORDER BY at DESC, rowid DESC LIMIT 1"
    found = port.rows(sql, (READ, file_id) if file_id else (READ,))
    return [tuple(r) for r in json.loads(found[0]["text"])] if found else None


def search_call() -> str:
    """The one Drive search of the newest sessions.csv in the store: CSV files only, up to 10, as Drive's title =
    matches words and a newer folder holding the word would come first (plan 216); storeplans keeps the exact name."""
    query = {"query": f"title = '{NAME}' and mimeType = 'text/csv' and '{store.folder()}' in ancestors",
             "orderBy": "modifiedTime desc", "pageSize": 10, "excludeContentSnippets": True}
    return f"search_files {json.dumps(query)}"


def read_move(port: PlanStore) -> tuple[str, str]:
    """How to come to the newest index's rows: (move, argument) - ("search", ""), ("read", its id), ("ready", its id or
    "" for no index yet)."""
    found = storeplans.newest_index(port, int(time.time() * 1000) - FRESH_MS)
    if found is None:
        return "search", ""
    newest = found[0]["id"] if found else ""
    return ("read", newest) if newest and rows_of(port, newest) is None else ("ready", newest)


def own_write(port: PlanStore) -> Optional[tuple[str, int]]:
    """The newest sessions.csv this ledger wrote: (its file id, when in ms); None when it wrote none."""
    rows = port.rows("SELECT key, at FROM pl_notes WHERE kind = ? AND key LIKE ? ORDER BY at DESC, rowid DESC LIMIT 1",
                     (storeplans.NEWEST, WROTE + "%"))
    return (str(rows[0]["key"])[len(WROTE):], int(rows[0]["at"] or 0)) if rows else None


def own_rows(port: PlanStore) -> set[tuple[str, str]]:
    """Every row of the index files this ledger wrote (written keeps each file's rows as read, under its id)."""
    out: set[tuple[str, str]] = set()
    for row in port.rows("SELECT r.text AS text FROM pl_notes AS w JOIN pl_notes AS r ON r.kind = ? AND "
                         "r.key = substr(w.key, ?) WHERE w.kind = ? AND w.key LIKE ?",
                         (READ, len(WROTE) + 1, storeplans.NEWEST, WROTE + "%")):
        out.update((str(n), str(f)) for n, f in json.loads(row["text"]))
    return out


def check(port: PlanStore) -> tuple[str, str, Any]:
    """The look at the newest index a session owes after its own write (plan 220): another session may have added an
    index at the same time, without this session's rows.

    Args:
        port: the ledger port.

    Returns:
        ("check:<own file>", "check", when it was written) from WAIT_MS after the write until an index search is
        read; ("read:<id>", "read", id) when that search shows a newest index this ledger has not read; else
        ("", "", None): it wrote none, the time has not come, or its own index (or one it read) is the newest.
    """
    own = own_write(port)
    if not own or int(time.time() * 1000) < own[1] + WAIT_MS:
        return "", "", None
    found = storeplans.newest_index(port, own[1] + WAIT_MS)
    if found is None:
        return f"check:{own[0]}", "check", own[1]
    newest = found[0]["id"] if found else ""
    if newest and rows_of(port, newest) is None:
        return f"read:{newest}", "read", newest
    return "", "", None


def owed_rows(port: PlanStore, sid: str) -> list[tuple[str, str]]:
    """The rows this session owes the newest index read here: its name absent, or held with another address this
    ledger never wrote (plan 220); the script merges only these (plan 223)."""
    have, wrote = dict(rows_of(port) or []), own_rows(port)
    return [r for r in wanted(port, sid) if have.get(r[0]) != r[1] and not (r[0] in have and r in wrote)]


def move(port: PlanStore, sid: str) -> tuple[str, str, Any]:
    """The next move this session owes the index: (key, kind, data), ("", "", None) when it owes none.

    Kinds: title (get_session once), search, read (data: the file id), write (data: the merged rows), check (the one
    look after its own write; data: when it wrote). A row is owed when the newest index read here lacks its name, or
    holds the name with another address that this ledger never wrote (plan 220: no writing in turns)."""
    ticket = port.ticket(sid) if sid else None
    if not store.folder() or not sid or is_lane(sid) or (ticket or {}).get("child"):
        return "", "", None
    missing = owed_rows(port, sid)
    if not missing:
        return check(port)
    if not names.title(port, names.own_id(sid)):
        return f"title:{names.own_id(sid)}", "title", None
    step, newest = read_move(port)
    if step != "ready":
        return f"{step}:{newest}", step, newest
    base = (rows_of(port, newest) or []) if newest else []
    merged = merge(base, missing)  # only the owed rows: a name another session took is left with it
    if merged == base:  # the newest index holds them already (an older one was read again): nothing to write
        return check(port)
    return "write:" + hashlib.sha256(json.dumps(merged).encode()).hexdigest()[:16], "write", merged


def words(port: PlanStore, sid: str, kind: str, data: Any) -> str:
    """The words of a move (an expected download or a kept create call is made here)."""
    if kind == "title":
        return ("Call get_session with no session_id, once: the harness keeps this session's app title, the name of its "
                "row in the sessions index (sessions.csv).")
    if kind == "search":
        return f"Search the sessions index: {search_call()}; the harness keeps what it shows."
    if kind == "check":
        return (f"Look once more at the sessions index, now that another session had time to write: {search_call()}; "
                "the harness keeps what it shows, and names a next move only when another session wrote after this one.")
    if kind == "read":
        fetch.expect(Path(port.path).parent, [{"fileId": data, "child": "the sessions index", "title": NAME,
                                               "kind": "index"}])
        return (f"Read the sessions index: download_file_content {json.dumps({'fileId': data})}; the harness reads its "
                "rows.")
    tag = fill.keep(port, sid, "create_file", {"title": NAME, "parentId": store.folder(), "textContent": render(data),
                                               "contentMimeType": "text/csv", "disableConversionToGoogleType": True})
    return (f"Write the sessions index with this session's rows ({', '.join(n for n, _ in data[-3:])}...): create_file "
            f"with title: {tag}, its only value (the harness fills the whole call). It adds a new sessions.csv at the "
            "store's top; the newest counts, and none is ever changed.")


def note(port: PlanStore, kind: str, key: str, text: str, sid: str) -> None:
    """Keep one index row of pl_notes (READ, SAID or ASKED)."""
    port.write(lambda con, rec: store.note(con, kind, "index", key, text, sid, int(time.time() * 1000)))


def newest_key(port: PlanStore, kind: str) -> str:
    """The key of the newest SAID or ASKED note; "" for none."""
    rows = port.rows("SELECT key FROM pl_notes WHERE kind = ? ORDER BY at DESC, rowid DESC LIMIT 1", (kind,))
    return str(rows[0]["key"]) if rows else ""


def holds(kind: str, data: Any) -> bool:
    """Whether a turn's end is held for a move: a check only from HOLD_MS after the write it follows (before that it
    is said with the next Drive answer, and holds nothing: plan 220)."""
    return kind != "check" or int(time.time() * 1000) >= int(data or 0) + HOLD_MS


def owed(port: PlanStore, sid: str) -> list[str]:
    """At a turn's end: ["the sessions index"] while this session owes it a move it was not held for yet (the script
    makes what it can first: indexsync.step)."""
    from harness.utils.sessions import indexsync  # indexsync reads this module: not at load time
    indexsync.step(port, sid)
    key, kind, data = move(port, sid)
    return ["the sessions index"] if key and holds(kind, data) and key != newest_key(port, ASKED) else []


def held(port: PlanStore, sid: str) -> str:
    """The words of the move a turn's end is held for, kept as asked (once a move); "" for none."""
    from harness.utils.sessions import indexsync  # indexsync reads this module: not at load time
    indexsync.step(port, sid)
    key, kind, data = move(port, sid)
    if not key or not holds(kind, data) or key == newest_key(port, ASKED):
        return ""
    note(port, ASKED, key, "", sid)
    return "Sessions index: " + words(port, sid, kind, data)


def written(port: PlanStore, event: Any) -> None:
    """After the create call of a sessions.csv: keep its rows as read, under the new file's id, and the new file as the
    newest index shown (storeplans.NEWEST, target index), so read_move takes it at once and no older search that showed
    none hides it (plan 215)."""
    given = event.input if isinstance(event.input, dict) else {}
    found = store.FILE_ID.search(json.dumps(event.response) if not isinstance(event.response, str) else event.response)
    if given.get("title") != NAME or not found:
        return
    fid, sid, now = found.group(1), event.session or "", int(time.time() * 1000)
    shown = json.dumps([{"id": fid, "title": NAME, "parent": str(given.get("parentId") or "")}])

    def change(con: Any, rec: Any) -> None:
        """Both notes in one write."""
        store.note(con, READ, "index", fid, json.dumps(parse(given.get("textContent"))), sid, now)
        store.note(con, storeplans.NEWEST, "index", f"written:{fid}", shown, sid, now)
    port.write(change)


def seen(port: PlanStore, event: Any) -> list[str]:
    """After a Drive or get_session answer: keep a written index, then name the next move once.

    Args:
        port: the ledger port.
        event: the hook call (a PostToolUse of a Drive tool or get_session counts).

    Returns:
        One note with the next move; [] when there is none or it was said already.
    """
    if event.kind != "PostToolUse" or not str(event.tool or "").endswith(TOOLS) or not event.session:
        return []
    if str(event.tool).endswith("__create_file"):
        written(port, event)
    from harness.utils.sessions import indexsync  # indexsync reads this module: not at load time
    indexsync.step(port, event.session)
    key, kind, data = move(port, event.session)
    if not key or key == newest_key(port, SAID):
        return []
    note(port, SAID, key, "", event.session)
    return ["Sessions index: " + words(port, event.session, kind, data)]


def caught(ledger: str | Path, file_id: str, strings: list[str]) -> str:
    """A downloaded sessions.csv: keep its rows as read in the ledger; the line the model sees.

    Args:
        ledger: the ledger's file.
        file_id: the index file's Drive id.
        strings: the download's texts (vault.texts and vault.saved).

    Returns:
        One line: how many sessions the index names, and their names.
    """
    text = next((s for s in strings if s.lstrip().lower().startswith(HEAD)), "")
    rows = parse(text)
    opened = Ledger.open(ledger)
    try:
        opened.write(lambda con: store.note(con, READ, "index", file_id, json.dumps(rows), "",
                                            int(time.time() * 1000)))
    finally:
        opened.close()
    names_ = ", ".join(n for n, _ in rows) or "none"
    return f"The harness read the sessions index: {len(rows)} session(s): {names_}."
