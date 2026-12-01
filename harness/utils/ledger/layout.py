"""Layout: the store as one tree per project (the user's design of 2026-11-22). Every ledger copy and ticket goes in
it; the store's old db and tickets folders take no new file:

  store/<project>/sessions/<platform id>/      every copy of one session but its plans' close copies (session-...);
                                               its address in the sessions index (plan 214)
  store/<project>/P<plan>-<title>/             a normal plan's close copy (plan-...), an orchestra parent's (parent-...)
  store/<project>/P<plan>-<title>/<child>/     a child's ticket.csv and its copies (child-...)

The project is the repository's name. A copy's Drive name is short (short_name): <scope>-<why>-<UTC date>-<time>-<copy
number>.db.xz; its long name stays its record's title and its local file's name (store.begin). Harness code cannot call
Drive: path_words gives the model the calls that find or make each level not known yet, and keeps the path as asked
(store.path rows); placed, run by the hook on each Drive answer, keeps a level's id (store.folder rows: target its
name, key its parent's id) when its name is on an asked path and its parent is the store folder or a folder already
kept. The first folder seen for a name and parent counts."""
from __future__ import annotations

import json
import re
import time
from typing import TYPE_CHECKING, Optional

from harness.utils.ledger import places
from harness.utils.ledger.store import EXPORT, FOLDER, FOLDER_MIME, UPLOADED, folder, folder_entries, note
from harness.utils.plan import tickets
from harness.utils.shapes import PlanStore, Ticket

if TYPE_CHECKING:
    from harness.utils.contracts import Event

WHY = {"plan-close": "close", "turn-end": "turn"}  # a reason's word in a copy's name; the others are their own
PATH = "store.path"  # target = a folder path the harness asked for (names joined by /), key = the store folder's id
SLUG = re.compile(r"[^a-z0-9]+")
PARENT_ASKED = re.compile(r"parentId\s*=\s*\\*'([A-Za-z0-9_-]{10,})")  # the folder a search call names
CHOSE = " Drive showed {count} folders named {name}: the harness kept the oldest, this one; choose none, make none."
FOUND = 100  # results a folder search asks for: Drive's title = matches words, so other names come first (plan 216)


def slug(text: str, most: int = 40) -> str:
    """A title as a folder name: lower case words joined by -, at most most characters.

    Args:
        text: the title.
        most: the longest result.

    Returns:
        The slug; "plan" when nothing is left.
    """
    return SLUG.sub("-", str(text).lower()).strip("-")[:most].rstrip("-") or "plan"


def project_of(repo_url: str) -> str:
    """The project folder's name: the repository's name, without .git.

    Args:
        repo_url: the repository's URL (https or ssh).

    Returns:
        Its last part, e.g. AISDLC; the harness project's name for none (places.harness_project).
    """
    name = str(repo_url).strip().rstrip("/").replace(":", "/").split("/")[-1]
    return (name[:-4] if name.endswith(".git") else name) or places.harness_project()


def plan_path(repo_url: str, plan: int | str, title: str, child: str = "") -> list[str]:
    """The folders of a delegated plan in the store: [project, P<plan>-<title>] and the child's subtask folder.

    Args:
        repo_url: the repository the plan works in.
        plan: the plan's number.
        title: the plan's title.
        child: a child's name; "" for the plan's own folder.

    Returns:
        The names, from the store folder down, e.g. ["AISDLC", "P51-login-page", "api"].
    """
    return [project_of(repo_url), f"P{plan}-{slug(title)}"] + ([child] if child else [])


def scope_path(ticket: Optional[Ticket], reason: str, repo: str = "", sid: str = "") -> tuple[str, list[str]]:
    """The scope of a ledger copy and the folder it goes to: a child's copy to its subtask folder (the path its brief
    names), an orchestra parent's or a normal plan's close copy to its plan's folder, any other copy of the session
    (open plan or none) to the session's own folder, <project>/sessions/<platform id>/ (plan 214: the sessions
    index names it, so it must hold every copy that resume may need).

    Args:
        ticket: the session's newest ticket.
        reason: the copy's reason (store.REASONS).
        repo: the name of the repository the copy is asked from; the project when no plan names one.
        sid: the session the copy is made for (names.folder names its folder).

    Returns:
        (child, parent, plan or session; the path's names from the store folder down).
    """
    from harness.utils.sessions import names  # names reaches the registry, which reaches the store: not at load time
    ticket = ticket or {}
    plan = tickets.numbered(ticket) or {}  # its folder keeps the plan's first number across revisions
    project = (run_path(plan) or [project_of(repo)])[0]
    role = ticket.get("child")
    if isinstance(role, dict):
        path = ((role.get("record") or {}).get("store") or {}).get("path")
        return "child", ([str(n) for n in path] if isinstance(path, list) and path else [project])
    if plan and reason == "plan-close" and run_path(plan):
        return ("parent" if plan.get("children") else "plan"), run_path(plan)
    return "session", [project_of(repo), "sessions", names.folder(sid)]  # the working folder's project, not a plan's:
    # one session has one folder, whatever repository its plans work in


def newest_copy(port: PlanStore, before: Optional[int] = None) -> int:
    """The time of the newest copy this ledger made that the store holds: a store.export record of this ledger with a
    store.uploaded row for its number (a child's copy in the store has no export record here, so it does not count).

    Args:
        port: the harness ledger.
        before: only a copy made before this time, in ms; None for the newest of all.

    Returns:
        The copy's time in ms, or 0 when none is.
    """
    rows = port.rows("SELECT e.text, e.at FROM pl_notes e WHERE e.kind = ? AND EXISTS "
                     "(SELECT 1 FROM pl_notes u WHERE u.kind = ? AND u.key = e.key) ORDER BY e.at DESC, e.rowid DESC",
                     (EXPORT, UPLOADED))
    for row in rows:
        at = int(json.loads(row["text"] or "{}").get("at") or row["at"] or 0)
        if before is None or at < before:
            return at
    return 0


def since_of(port: PlanStore, ticket: Optional[Ticket], scope: str) -> int:
    """Where a copy's slice starts (export.sliced). A session copy starts when the newest copy this ledger made and the
    store holds was made, of any kind, so copies follow one another with no gap; 0 (the whole ledger) when there is
    none. A child copy starts at its plan's first event (the ticket's draft: presented, revised, approved...). A plan
    or parent copy starts at the newest copy made before that first event, so the rows from before the plan are kept
    once, in a copy; 0 when there is none.

    Args:
        port: the harness ledger.
        ticket: the session's newest ticket.
        scope: the copy's scope (scope_path).

    Returns:
        The time in ms, or 0.
    """
    if scope == "session":
        return newest_copy(port)
    draft = (ticket or {}).get("draft") or ((ticket or {}).get("child") or {}).get("draft") or ""
    rows = port.rows("SELECT MIN(at) AS at FROM (SELECT at FROM pl_plan_events WHERE plan_id = ? UNION ALL "
                     "SELECT at FROM pl_plan_revs WHERE plan_id = ?)", (draft, draft)) if draft else []
    first = int(rows[0]["at"] or 0) if rows else 0
    if scope == "child" or not first:
        return first
    return newest_copy(port, first)


def short_name(scope: str, reason: str, at_ms: int, seq: int) -> str:
    """A copy's Drive name: <scope>-<why>-<UTC date>-<time>-<copy number>.db.xz, e.g. child-stop-2026-11-22-1030-12.db.xz.

    Args:
        scope: child, parent, plan or session (scope_path).
        reason: the copy's reason (store.REASONS); plan-close is close, turn-end is turn.
        at_ms: when the copy was asked, in ms.
        seq: the copy's number in its ledger, which keeps the name one of a kind.

    Returns:
        The name.
    """
    stamp = time.strftime("%Y-%m-%d-%H%M", time.gmtime(at_ms / 1000))
    return f"{scope}-{WHY.get(reason, reason)}-{stamp}-{seq}.db.xz"


def run_path(plan: dict, child: str = "") -> list[str]:
    """The store folder of a delegated plan, or of one of its children: plan_path of its first repo's URL, its number
    and its title. Its tickets, its spawn and its close all ask it here, so they name the same folders.

    Args:
        plan: the approved plan (id, title, repos).
        child: a child's name; "" for the plan's own folder.

    Returns:
        The names from the store folder down; [] for a plan that names no repo URL.
    """
    url = next((str(s.get("url")) for s in (plan.get("repos") or {}).values()
                if isinstance(s, dict) and s.get("url")), "")
    return plan_path(url, plan.get("id", ""), plan.get("title", ""), child) if url else []


def folder_id(port: PlanStore, name: str, parent: str) -> str:
    """The Drive id of the folder of this name under this parent, as a Drive answer showed it (the first one seen).

    Args:
        port: the harness ledger.
        name: the folder's name.
        parent: its parent's Drive id.

    Returns:
        Its id; "" when no answer showed it.
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND target = ? AND key = ? ORDER BY at, rowid LIMIT 1",
                     (FOLDER, name, parent)) if parent else []
    return rows[0]["text"] if rows else ""


def held_path(port: PlanStore, names: list[str]) -> tuple[str, int]:
    """How far down a path of the store the ledger knows the folders.

    Args:
        port: the harness ledger.
        names: the path's names from the store folder down (plan_path).

    Returns:
        (the id of the deepest known folder, the number of levels known); (the store folder, 0) when none is known,
        ("", 0) when no store folder is set.
    """
    parent, known = folder(), 0
    if not parent:
        return "", 0
    for name in names:
        found = folder_id(port, name, parent)
        if not found:
            break
        parent, known = found, known + 1
    return parent, known


def path_words(port: PlanStore, sid: str, names: list[str], last_only: bool = False) -> tuple[str, str]:
    """Keep that the harness asks for this path, and say the Drive calls that find or make each level not known yet.

    Args:
        port: the harness ledger.
        sid: the session that asks.
        names: the path's names from the store folder down (plan_path).
        last_only: say only the last level's calls (its parent's are said just before, for a sibling).

    Returns:
        (the words for the model, "" when every level is known; the deepest folder's id, or the placeholder the model
        fills with the id Drive gives).
    """
    joined = "/".join(names)
    if not port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND target = ? AND key = ? LIMIT 1",
                     (PATH, joined, folder())):
        port.write(lambda con, rec: note(con, PATH, joined, folder(), "", sid, int(time.time() * 1000)))
    parent, known = held_path(port, names)
    placeholder = f"<the id Drive gave for {names[-1]}>"
    if known == len(names):
        return "", parent
    if last_only and known < len(names) - 1:  # the levels above were said just before, for a sibling
        return "", placeholder
    return level_words(port, sid, names, known, parent), placeholder


def level_words(port: PlanStore, sid: str, names: list[str], level: int, parent: str) -> str:
    """The two short Drive calls that find, and make when none, the folder names[level] under a folder whose real
    Drive id is known. Each is kept whole (utils/forge/fill.py) with that id as parent; the model sends only its tag,
    and the hook fills the kept call. Only this level is said: the next is said when Drive's answer records this one
    (placed).

    Args:
        port: the harness ledger.
        sid: the session that sends the calls.
        names: the path's names from the store folder down.
        level: the index of the folder to find.
        parent: its parent's Drive id.

    Returns:
        The words for the model.
    """
    from harness.utils.forge import fill  # fill reads this module's held_path: imported here, not above
    name, joined = names[level], "/".join(names)
    find = fill.keep(port, sid, "search_files", {  # unsorted, Drive's title = matches words, 5 a page (plan 216);
        "query": f"title = '{name}' and mimeType = '{FOLDER_MIME}' and parentId = '{parent}'", "pageSize": FOUND,
        "orderBy": "modifiedTime asc", "excludeContentSnippets": True})  # sorted: the exact name only, oldest first
    make = fill.keep(port, sid, "create_file", {"title": name, "contentMimeType": FOLDER_MIME, "parentId": parent})
    return (f"First find the store's folder {joined}, one level at a time; the harness reads each answer of Drive, "
            f"keeps the folder's id and says the next level. Level {level + 1} of {len(names)}, {name}:\n"
            f"  search_files with query: {find}\n"
            f"  If Drive lists none, create_file with title: {make}\n"
            "  Each tag is a complete call: the harness's hook puts the whole call it kept in its place. When Drive "
            "shows several folders of this name, choose none and make none: the harness keeps the oldest and says the "
            "next call (plan 218).")


def asked_names(port: PlanStore) -> set[str]:
    """The folder names of every path the harness asked for under the store folder.

    Args:
        port: the harness ledger.

    Returns:
        The names.
    """
    rows = port.rows("SELECT target FROM pl_notes WHERE kind = ? AND key = ?", (PATH, folder())) if folder() else []
    return {n for r in rows for n in str(r["target"]).split("/") if n}


def placed(port: PlanStore, event: Event) -> list[str]:
    """Keep the id of each level of an asked path that a Drive tool's answer shows: a folder whose name is on an asked
    path, whatever its case (Drive's title search ignores case: plan 171), and whose parent (its parentId or parents,
    else the folder the call names) is the store folder or a folder already kept; it is kept under the asked name. Of
    two folders with one name and parent in an answer, the oldest (createdTime) is kept, so every session takes the
    same one (plan 216); once kept, a name and parent keep their folder.

    Args:
        port: the harness ledger.
        event: the PostToolUse hook call of an MCP tool; its input and response are read.

    Returns:
        A note per folder newly kept.
    """
    root = folder()
    if not root or not str(event.tool or "").startswith("mcp__") or event.kind != "PostToolUse":
        return []
    if event.session and event.cwd:
        places.keep_working(port, event.session, event.cwd)  # the folder the Drive tool reads from
    wanted = {n.lower(): n for n in asked_names(port)}  # Drive's title search ignores case
    if not wanted:
        return []
    named = PARENT_ASKED.search(json.dumps(event.input or {}, ensure_ascii=False))
    known = {root} | {str(r["text"]) for r in port.rows("SELECT text FROM pl_notes WHERE kind = ?", (FOLDER,))}
    news: dict[tuple[str, str], tuple[str, str]] = {}  # (name, parent): (createdTime, id)
    count: dict[tuple[str, str], int] = {}  # how many folders of one name and parent the answer shows (plan 218)
    for entry in folder_entries(event.response):
        shown, parents = str(entry.get("title") or entry.get("name")), entry.get("parents")
        name = wanted.get(shown.lower(), "")  # the asked name, whatever the case Drive shows it in
        parent = str(entry.get("parentId") or (parents[0] if isinstance(parents, list) and parents else "")
                     or (named.group(1) if named else ""))
        made = str(entry.get("createdTime") or "~")  # no time: after any time, so the first such one stays
        if entry.get("mimeType") == FOLDER_MIME and name and parent in known and not folder_id(port, name, parent):
            count[(name, parent)] = count.get((name, parent), 0) + 1
            if (name, parent) not in news or made < news[(name, parent)][0]:
                news[(name, parent)] = (made, str(entry["id"]))
    at = int(time.time() * 1000)
    if news:
        port.write(lambda con, rec: [note(con, FOLDER, n, p, i, event.session, at) for (n, p), (_, i) in news.items()])
    return [f"The store's {n} folder is Drive folder {i}." + (CHOSE.format(count=count[(n, p)], name=n)
                                                               if count[(n, p)] > 1 else "")
            + next_words(port, event.session, n, i) for (n, p), (_, i) in news.items()]


def next_words(port: PlanStore, sid: str, name: str, found: str) -> str:
    """The short calls for the level under a folder just kept, on each asked path where that folder is the deepest one
    known.

    Args:
        port: the harness ledger.
        sid: the session that sends the calls.
        name: the folder's name.
        found: its Drive id.

    Returns:
        "\n" and the words of each next level (level_words); "" when no asked path goes deeper.
    """
    said: list[str] = []
    for row in port.rows("SELECT target FROM pl_notes WHERE kind = ? AND key = ? ORDER BY rowid", (PATH, folder())):
        names = [n for n in str(row["target"]).split("/") if n]
        level = names.index(name) + 1 if name in names else 0
        if level and level < len(names) and held_path(port, names) == (found, level):
            said.append(level_words(port, sid, names, level, found))
    return "\n" + "\n".join(said) if said else ""
