"""Store plans (plan 188, Look-back step 1): a plan's number across sessions, and the store's plan folders and ledger
copies as Drive answers show them.

Every ledger numbers its plans from 1 (join.py), so a new session's plan 1 would clash with the older plan 1 the store
names (P1-<title>). The hook reads each answer of the Drive tool search_files whose query names the store's folder
(store.folder) and keeps, once each:
- each plan folder it shows (a folder titled P<n>-<slug>): a pl_notes row of kind PLAN_FOLDER (target its title, key its
  Drive id, text its parent's id);
- each ledger copy it shows (a .db.xz or .db.gz whose short name starts plan-, parent-, child- or session-): a row of kind
  COPY (target its title, key its Drive id, text its parent's id);
- for a search of the whole store newest first (store_wide), one row of kind NEWEST per answer, its copies in order as
  text: sessions.resume reads which copy is newest, and whether the search is fresh;
- for the load listing (load_call, plan 229: every ledger copy of the store, page by page), one row of kind PAGE_NOTE per
  answer (text: its next page token, its copies and their bytes, whether it is a first page); the hook's line names the
  next page's call, or says the listing is done, and listing reads the newest listing whole.
A plan the form approves takes the next number after the highest the ledger or the store holds (carry_on, called by
utils/plan/opening.py), so numbers carry on from the store; a child's grant plan keeps the ledger's own count. The desk
id (pd-<time>-<random>) stays the key that never clashes: two sessions planning at once may still take one number.
Harness code cannot call Drive: a fresh ledger's plan_present names the one search (search_call)."""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from typing import Any, Optional

from harness.utils.ledger import store
from harness.utils.ledger.recorder import Recorder
from harness.utils.shapes import PlanStore

PLAN_FOLDER, COPY = "store.plan_folder", "store.copy"
SEARCHED = "store.folder_searched"  # a plan folder whose copies a search showed newest first
NEWEST = "store.newest_search"  # a newest-first search: target store, a folder id or index; its files in order (212, 214)
INDEX_NAME = "sessions.csv"  # the sessions index at the store's top (utils/sessions/index.py, plan 214)
IN_PARENTS = re.compile(r"'([^']+)' in parents")
FOLDER_TITLE = re.compile(r"^P(\d+)-[a-z0-9-]*$")
COPY_TITLE = re.compile(r"^(plan|parent|child|session)-[a-z-]+-\d{4}-\d{2}-\d{2}-\d{4}-\d+\.db\.(xz|gz)$")
OLD = "store.old_copy"  # a copy named the long way, from before short names: only a load reads it
OLD_TITLE = re.compile(r"^[0-9a-f]{8}-[0-9a-f-]{27}__.+\.db\.(gz|xz)$")
SEARCH = "search_files"  # the Drive tool's search (mcp__<server>__search_files)
SHOWN = 20  # folders the named search asks for, newest first: 100 made an answer too big for the hook
PAGE_NOTE = "store.load_page"  # one answer of the load listing
LOAD_PAGE = 50  # copies a page of the load listing asks for: half of what was too big in plan 189
LOAD_MARK = "title contains '.db.xz'"  # the words that make a store search the load listing
FRESH_MS = 60 * 60 * 1000  # a listing older than this is listed again


def under_store(event: Any) -> bool:
    """Whether a hook call is the answer of a Drive search whose query names the store's folder.

    Args:
        event: the hook call.

    Returns:
        True for a PostToolUse of an MCP tool ending in search_files whose input names the store folder's id.
    """
    root = store.folder()
    tool = str(getattr(event, "tool", "") or "")
    return bool(root and getattr(event, "kind", "") == "PostToolUse" and tool.startswith("mcp__")
                and tool.endswith("__" + SEARCH) and root in json.dumps(getattr(event, "input", None) or {}))


def seen(port: PlanStore, event: Any) -> list[str]:
    """Keep each plan folder and ledger copy a Drive search under the store shows, once each.

    Args:
        port: the ledger port.
        event: a hook call (only a Drive search under the store is read).

    Returns:
        One line when something new was kept: the highest plan folder the store shows; for a page of the load listing,
        one more line: the next page's call, or that the listing is done; [] otherwise.
    """
    if not under_store(event):
        return []
    found, size = found_in(store.folder_entries(event.response))
    page = load_page(event, sum(1 for f in found if f[0] in (COPY, OLD)), size)
    if page:
        found.append((PAGE_NOTE, "load", str(getattr(event, "call", "") or uuid.uuid4().hex), json.dumps(page)))
    folder = newest_first(event)
    if folder:
        found.append((SEARCHED, folder, folder, ""))
    target = newest_target(event)  # resume reads which copies (or index) are newest, and when
    shown = ([{"id": str(e.get("id") or ""), "title": INDEX_NAME, "parent": str(e.get("parentId") or "")}
              for e in store.folder_entries(event.response) if str(e.get("title") or e.get("name") or "") == INDEX_NAME]
             if target == "index" else
             [{"id": fid, "title": title, "parent": parent} for kind, title, fid, parent in found if kind == COPY])
    if target and (shown or target == "index"):  # an index search that shows none says the store holds none yet
        found.append((NEWEST, target, str(getattr(event, "call", "") or uuid.uuid4().hex), json.dumps(shown)))

    new = keep(port, found, getattr(event, "session", ""))
    folders, copies = sum(1 for n in new if n[0] == PLAN_FOLDER), sum(1 for n in new if n[0] == COPY)
    lines = [f"The store shows plan folders up to P{floor_of(port)}: a plan approved here takes a higher number "
             f"({folders} plan folders and {copies} ledger copies kept)."] if folders + copies else []
    return lines + (page_words(port) if page else [])


def found_in(entries: list[dict[str, Any]]) -> tuple[list[tuple[str, str, str, str]], int]:
    """The plan folders and ledger copies Drive entries show, as (kind, title, id, parent), and the copies' bytes."""
    found, size = [], 0
    for e in entries:
        title, fid = str(e.get("title") or e.get("name") or ""), str(e.get("id") or "")
        parent = str(e.get("parentId") or "")
        if FOLDER_TITLE.match(title) and e.get("mimeType") == store.FOLDER_MIME:
            found.append((PLAN_FOLDER, title, fid, parent))
        elif COPY_TITLE.match(title) or OLD_TITLE.match(title):
            found.append((COPY if COPY_TITLE.match(title) else OLD, title, fid, parent))
            size += int(str(e.get("fileSize") or 0)) if str(e.get("fileSize") or 0).isdigit() else 0
    return found, size


def keep(port: PlanStore, found: list[tuple[str, str, str, str]], sid: str) -> list[tuple[str, str, str, str]]:
    """Keep each (kind, title, id, parent) row not kept yet, once each; the rows that are new."""
    def write(con: sqlite3.Connection, rec: Any) -> list[tuple[str, str, str, str]]:
        new = []
        for kind, title, fid, parent in found:
            if not con.execute("SELECT 1 FROM pl_notes WHERE kind = ? AND key = ?", (kind, fid)).fetchone():
                store.note(con, kind, title, fid, parent, sid, int(time.time() * 1000))
                new.append((kind, title, fid, parent))
        return new
    return port.write(write) if found else []


def load_call(token: str = "") -> str:
    """The Drive search of the load listing: every ledger copy under the store, LOAD_PAGE a page.

    Args:
        token: the next page token an answer gave; "" for the first page.

    Returns:
        "search_files {...}", the call as the model makes it.
    """
    query = f"'{store.folder()}' in ancestors and ({LOAD_MARK} or title contains '.db.gz')"
    args = {"query": query, "pageSize": LOAD_PAGE, "excludeContentSnippets": True}
    return f"search_files {json.dumps({**args, **({'pageToken': token} if token else {})})}"


def load_page(event: Any, files: int, size: int) -> Optional[dict[str, Any]]:
    """The page a search answer is, when it is the load listing's.

    Args:
        event: a hook call under the store (seen checked that).
        files: the ledger copies the answer shows.
        size: their bytes.

    Returns:
        {next, files, bytes, first}: the answer's next page token ("" for the last page) and whether the call asked
        the first page; None for any other search.
    """
    given = getattr(event, "input", None) or {}
    if LOAD_MARK not in str(given.get("query") or ""):
        return None
    answer = event.response
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            answer = {}
    token = str(answer.get("nextPageToken") or "") if isinstance(answer, dict) else ""
    return {"next": token, "files": files, "bytes": size, "first": not given.get("pageToken")}


def listing(port: PlanStore, since: int) -> Optional[dict[str, Any]]:
    """The newest load listing read at since or later, its pages summed from its first page on.

    Args:
        port: the ledger port.
        since: the oldest time in ms that counts.

    Returns:
        {next, files, bytes, pages}: next is the last page's token ("" once the listing is done); None when no first
        page was read since then.
    """
    pages = [json.loads(r["text"]) for r in port.rows(
        "SELECT text FROM pl_notes WHERE kind = ? AND at >= ? ORDER BY at, rowid", (PAGE_NOTE, since))]
    starts = [i for i, p in enumerate(pages) if p.get("first")]
    if not starts:
        return None
    run = pages[starts[-1]:]
    return {"next": str(run[-1].get("next") or ""), "files": sum(int(p.get("files") or 0) for p in run),
            "bytes": sum(int(p.get("bytes") or 0) for p in run), "pages": len(run)}


def page_words(port: PlanStore) -> list[str]:
    """The hook's line after a page of the load listing: the next page's call, or that the listing is done.

    Args:
        port: the ledger port.

    Returns:
        One line, or two when a next page is named.
    """
    held = listing(port, int(time.time() * 1000) - FRESH_MS) or {"next": "", "files": 0, "pages": 0}
    if held["next"]:
        return [f"Store listing: {held['pages']} page(s) read, {held['files']} copies so far. Make the next page's "
                "Google Drive call as given:", load_call(held["next"])]
    return [f"Store listing done: {held['files']} copies in {held['pages']} page(s). Make the load call that named this "
            "search again: it now names the downloads the memory lacks."]


def newest_first(event: Any) -> str:
    """The plan folder whose copies a Drive search showed newest first ("'<id>' in parents" ordered by modifiedTime
    desc), so the close copy, the newest, was in its answer when the folder holds one.

    Args:
        event: a hook call under the store (seen checked that).

    Returns:
        The folder's Drive id; "" for any other search.
    """
    given = getattr(event, "input", None) or {}
    found = IN_PARENTS.search(str(given.get("query") or ""))
    return found.group(1) if found and str(given.get("orderBy") or "").startswith("modifiedTime desc") else ""


def store_wide(event: Any) -> bool:
    """Whether a Drive search under the store looked at the whole store newest first: "'<store>' in ancestors", no
    "in parents", ordered by modifiedTime desc (sessions.resume's search).

    Args:
        event: a hook call under the store (seen checked that).

    Returns:
        True for such a search.
    """
    given = getattr(event, "input", None) or {}
    query = str(given.get("query") or "")
    return (f"'{store.folder()}' in ancestors" in query and not IN_PARENTS.search(query)
            and str(given.get("orderBy") or "").startswith("modifiedTime desc"))


def newest_target(event: Any) -> str:
    """What a newest-first search under the store looked at: "index" (sessions.csv), a folder's id ("'<id>' in
    parents"), "store" (store_wide); "" for a search with no newest-first order.

    Args:
        event: a hook call under the store (seen checked that).

    Returns:
        The target.
    """
    given = getattr(event, "input", None) or {}
    query = str(given.get("query") or "")
    if not str(given.get("orderBy") or "").startswith("modifiedTime desc"):
        return ""
    if INDEX_NAME in query:
        return "index"
    found = IN_PARENTS.search(query)
    return found.group(1) if found else ("store" if store_wide(event) else "")


def newest_copies(port: PlanStore, since: int, target: str = "store") -> Optional[list[dict[str, str]]]:
    """The copies the newest newest-first search of a target showed (the store, or a folder's id), in its order, when
    it was read at since or later.

    Args:
        port: the ledger port.
        since: the oldest time in ms that counts.
        target: "store" (a store-wide search; plan 212 kept it as "newest") or a folder's Drive id.

    Returns:
        [{id, title, parent}] newest first; None when no such search was read since then.
    """
    targets = ("store", "newest") if target == "store" else (target, target)
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND target IN (?, ?) AND at >= ? "
                     "ORDER BY at DESC, rowid DESC LIMIT 1", (NEWEST, *targets, since))
    return json.loads(rows[0]["text"]) if rows else None


def newest_index(port: PlanStore, since: int) -> Optional[list[dict[str, str]]]:
    """The sessions.csv files the newest index search showed (newest first), when it was read at since or later.

    Args:
        port: the ledger port.
        since: the oldest time in ms that counts.

    Returns:
        [{id, title, parent}], [] when the store holds none; None when no index search was read since then.
    """
    return newest_copies(port, since, "index")


def searched(port: PlanStore, folder: str) -> bool:
    """Whether a plan folder's copies were seen in a newest-first search (newest_first).

    Args:
        port: the ledger port.
        folder: the folder's Drive id.

    Returns:
        True once such a search's answer was read.
    """
    return bool(port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND key = ? LIMIT 1", (SEARCHED, folder)))


def highest(titles: list[str]) -> int:
    """The highest plan number of plan folder titles (P<n>-...); 0 for none."""
    return max([int(m.group(1)) for t in titles if (m := FOLDER_TITLE.match(str(t)))] or [0])


def floor(con: sqlite3.Connection) -> int:
    """The highest plan number of the plan folders kept, read on a connection; 0 for none."""
    return highest([r[0] for r in con.execute("SELECT target FROM pl_notes WHERE kind = ?", (PLAN_FOLDER,))])


def floor_of(port: PlanStore) -> int:
    """The highest plan number of the plan folders kept, read through the port; 0 for none."""
    return highest([r["target"] for r in port.rows("SELECT target FROM pl_notes WHERE kind = ?", (PLAN_FOLDER,))])


def carry_on(con: sqlite3.Connection) -> None:
    """Before a plan the form approves is numbered: make the next number come after the highest plan folder the store
    showed, when the ledger's own next number is not higher already (rec_plans' AUTOINCREMENT sequence is raised).

    Args:
        con: the connection of the approval's transaction.
    """
    top = floor(con)
    if not top or Recorder.next_id(con, "rec_plans", "id") > top:
        return
    if con.execute("SELECT 1 FROM sqlite_sequence WHERE name = 'rec_plans'").fetchone():
        con.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = 'rec_plans'", (top,))
    else:
        con.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('rec_plans', ?)", (top,))


def fresh(port: PlanStore) -> bool:
    """Whether a ledger has a store and has seen none of its plan folders and approved no plan by the form yet: its
    first plan should carry on from the store's numbers."""
    return bool(store.folder() and not port.rows("SELECT 1 AS x FROM rec_plans WHERE reason = 'form' LIMIT 1")
                and not port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? LIMIT 1", (PLAN_FOLDER,)))


def search_call() -> str:
    """The one Drive search that shows the store's plan folders, newest first."""
    query = f"mimeType = '{store.FOLDER_MIME}' and '{store.folder()}' in ancestors and title contains 'P'"
    return f"search_files {json.dumps({'query': query, 'orderBy': 'modifiedTime desc', 'pageSize': SHOWN, 'excludeContentSnippets': True})}"


def copies(port: PlanStore, old: bool = False) -> list[dict[str, str]]:
    """The ledger copies kept from the store's answers: [{id, title, parent}], oldest kept first; with old, the copies
    named the long way (OLD, plan 230) too, after the others."""
    kinds = (COPY, OLD) if old else (COPY, COPY)
    return [{"id": r["key"], "title": r["target"], "parent": r["text"]}
            for r in port.rows("SELECT key, target, text FROM pl_notes WHERE kind IN (?, ?) "
                               "ORDER BY kind = ?, at, rowid", (*kinds, OLD))]


def own_folders(port: PlanStore) -> set[str]:
    """The Drive ids of the store folders this ledger found or made for itself (store.FOLDER notes: text is the id),
    its own plan folders among them; a plan folder not in it was another session's.

    Args:
        port: the ledger port.

    Returns:
        The folder ids.
    """
    return {r["text"] for r in port.rows("SELECT text FROM pl_notes WHERE kind = ?", (store.FOLDER,)) if r["text"]}


def plan_folders(port: PlanStore, number: int) -> list[dict[str, str]]:
    """The plan folders kept for one plan number (P<number>-...): [{id, title, parent}]; two sessions may have one each."""
    return [{"id": r["key"], "title": r["target"], "parent": r["text"]}
            for r in port.rows("SELECT key, target, text FROM pl_notes WHERE kind = ? ORDER BY at, rowid", (PLAN_FOLDER,))
            if (m := FOLDER_TITLE.match(r["target"] or "")) and int(m.group(1)) == int(number)]
