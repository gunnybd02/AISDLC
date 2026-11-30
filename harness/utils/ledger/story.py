"""Story (plan 188, Look-back step 2): one plan's story, read from the ledger and the memory, never written.

A plan is known by its desk id (pd-<time in ms, base 36>-<6 hex>), which no two sessions share. By number it is the plan
whose first approval took that number (the ref of its first approved event). In the ledger the number is its own; in the
memory a copy's plan ids are mapped (join.py, mem_plan_ids) while each approved event keeps the copy's own number, so a
plan there is found by that number and its rows are read through the map, by its session. A number that is a later
revision's id names its plan (id 180 is plan 179's second revision). The ledger's plan comes first; the same number in
other sessions' records is listed by desk id, to be asked by id.

A child's own record is in the memory when its ticket there names it (child.name, child.plan, child.parent); else the
copy its parent's ticket kept (crew stored: fileId, title) is named with its download and kept as expected (fetch), so
the hook joins it. A plan in neither names its copy the store showed (utils/ledger/storeplans.py), or the one store
search. The only thing written is that expectation, as the close writes it."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from harness.utils.ledger import fetch, store, storeplans
from harness.utils.ledger.join import memory_of
from harness.utils.shapes import PlanStore

MOST = 40  # lines of a story; the rest is read with db_query
SHOWN = 8  # items of one list shown
COPY_NUMBER = re.compile(r"-(\d+)\.db\.(?:xz|gz)$")  # a copy's own number, the end of its name


class Reader:
    """One database read only: rows(sql, args) -> rows readable by column name, as the ledger port gives them."""

    def __init__(self, path: str | Path) -> None:
        """Keep the path.

        Args:
            path: the database file (the ledger or the memory).
        """
        self.path = Path(path)

    def rows(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        """The rows of one SELECT, on a read-only connection.

        Args:
            sql: the query.
            args: its parameters.

        Returns:
            The rows, readable by column name.
        """
        con = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            return con.execute(sql, tuple(args)).fetchall()
        finally:
            con.close()


@dataclass
class Found:
    """A plan found: where (ledger or memory), its desk id, its number in its own ledger, its plan ids in this
    database (one per approved revision), the session that approved it, and the number asked when that was a later
    revision's id (0 otherwise)."""
    where: str
    path: Path
    desk: str
    number: int
    ids: list[int] = field(default_factory=list)
    sid: str = ""
    asked: int = 0


def places(ledger: str | Path) -> list[tuple[str, Path]]:
    """The databases a plan is looked for in: the ledger, then the memory when there is one."""
    memory = memory_of(ledger)
    return [("ledger", Path(ledger))] + ([("memory", memory)] if memory.is_file() else [])


def find(ledger: str | Path, plan: Optional[int] = None, desk: str = "") -> list[Found]:
    """The plans of a number (or the plan of a desk id), the ledger's first, then the memory's not in the ledger.

    Args:
        ledger: the ledger's path.
        plan: a plan number (a first approval's ref, or a later revision's).
        desk: a desk id (pd-...).

    Returns:
        Each plan found; [] for none.
    """
    out: list[Found] = []
    for where, path in places(ledger):
        r = Reader(path)
        desks = ([desk] if desk else [x["plan_id"] for x in r.rows(
            "SELECT DISTINCT plan_id FROM pl_plan_events WHERE event = 'approved' AND ref = ?", (int(plan or 0),))])
        for d in desks:
            approved = r.rows("SELECT ref, sid FROM pl_plan_events WHERE plan_id = ? AND event = 'approved' AND ref IS "
                              "NOT NULL ORDER BY n", (d,))
            if not approved or any(f.desk == d for f in out):
                continue
            refs = [int(a["ref"]) for a in approved]
            ids = refs if where == "ledger" else [mapped(r, ref, a["sid"]) for ref, a in zip(refs, approved)]
            asked = int(plan) if plan and int(plan) != refs[0] else 0
            out.append(Found(where, path, d, refs[0], ids, approved[0]["sid"] or "", asked))
    return out


def mapped(r: Reader, ref: int, sid: str) -> int:
    """A copy's plan id as the memory holds it: through mem_plan_ids, by the session whose plan it is; the copy's own
    number when no map holds it."""
    rows = r.rows("SELECT m.new AS new FROM mem_plan_ids m JOIN rec_plans p ON p.id = m.new WHERE m.old = ? AND p.sid = ?",
                  (int(ref), sid))
    return int(rows[0]["new"]) if rows else int(ref)


def when(ms: Any) -> str:
    """A time in ms as UTC YYYY-MM-DD HH:MM; "?" for none."""
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(ms) / 1000)) if ms else "?"


def tell(ledger: str | Path, found: list[Found]) -> str:
    """The story of the first plan found, and a line naming the others of the same number by desk id.

    Args:
        ledger: the ledger's path (its folder holds the state the expectations go to).
        found: find's answer, not empty.

    Returns:
        The story, at most MOST lines.
    """
    head, others = found[0], found[1:]
    lines = plan_lines(ledger, head)
    if others:
        lines.append(f"Also {len(others)} more plan{'s' if len(others) > 1 else ''} numbered {head.number} in the memory "
                     f"(another session's own numbering): " + ", ".join(f"{f.desk} ({f.where})" for f in others[:SHOWN])
                     + "; ask lookback.plan with {id} for one of them.")
    if len(lines) > MOST:
        lines = lines[:MOST - 1] + [f"... {len(lines) - MOST + 1} more lines: read the rest with ledger.db_query."]
    return "\n".join(lines)


def plan_lines(ledger: str | Path, f: Found) -> list[str]:
    """The story of one plan, from the database it was found in."""
    r, marks = Reader(f.path), ",".join("?" * len(f.ids))
    revs = r.rows("SELECT rev, items FROM pl_plan_revs WHERE plan_id = ? ORDER BY rev", (f.desk,))
    items = json.loads(revs[-1]["items"]) if revs else {}
    lines = [f'Plan {f.number} "{items.get("title", "")}" ({f.desk}), read from the {f.where}']
    if f.asked:
        rank = f.ids.index(f.asked) + 1 if f.asked in f.ids else "?"
        lines.append(f"(id {f.asked} is revision {rank} of plan {f.number})")
    events = r.rows("SELECT event, rev, ref, at FROM pl_plan_events WHERE plan_id = ? ORDER BY n", (f.desk,))
    approved = [e for e in events if e["event"] == "approved"]
    lines.append(f"{len(revs)} revision{'s' if len(revs) != 1 else ''}: " + "; ".join(
        f"rev {e['rev']} approved {when(e['at'])} (id {e['ref']})" for e in approved))
    ended = card_end(r, f) if events and events[-1]["event"] not in ("delivered", "dropped") else ""
    if ended:
        lines.append(ended)
    elif events:
        lines.append(f"Now: {events[-1]['event']} {when(events[-1]['at'])}" + (
            f", {round((events[-1]['at'] - approved[0]['at']) / 60000)} minutes after its approval" if approved else ""))
    closed = r.rows("SELECT choice, summary FROM pl_plan_closures WHERE plan_id = ? ORDER BY at DESC LIMIT 1", (f.desk,))
    if closed:
        lines.append(f"Closed: {closed[0]['choice']}" + (f": {str(closed[0]['summary'])[:160]}" if closed[0]["summary"] else ""))
    steps = [s.get("commit", "") for s in items.get("steps") or []]
    if steps:
        lines.append(f"Steps ({len(steps)}): " + "; ".join(steps[:SHOWN]))
    commits = r.rows(f"SELECT commit_sha FROM rec_commits WHERE plan_id IN ({marks}) ORDER BY at", tuple(f.ids))
    if commits:
        lines.append(f"Commits ({len(commits)}): " + ", ".join(c["commit_sha"][:12] for c in commits[:SHOWN]))
    runs = r.rows(f"SELECT ok, at FROM pl_verify WHERE plan_id IN ({marks}) ORDER BY at", tuple(f.ids))
    if runs:
        green = [x for x in runs if x["ok"]]
        lines.append(f"Verify: {len(runs)} runs, {len(green)} green, {len(runs) - len(green)} red"
                     + (f"; the last green {when(green[-1]['at'])}" if green else ""))
    kept = r.rows(f"SELECT id FROM pl_behaviors WHERE plan_id IN ({marks}) AND op = 'add' ORDER BY at", tuple(f.ids))
    behaviours = list(dict.fromkeys(b["id"] for b in kept))  # once each: every approved revision adds them again
    if behaviours:
        lines.append(f"Behaviours ({len(behaviours)}): " + ", ".join(behaviours[:SHOWN]))
    lines += children_lines(ledger, f, r)
    merged = [json.loads(n["text"] or "{}") for n in r.rows("SELECT text FROM pl_notes WHERE kind = 'mr.merged' ORDER BY at")]
    merged = [m for m in merged if m.get("desk") == f.desk or (f.where == "ledger" and not m.get("desk")
                                                                and m.get("plan") == f.number)]
    if merged:
        lines.append("Merged: " + "; ".join(f"#{m.get('number')} {m.get('title', '')} ({m.get('repo', '')})"
                                            for m in merged[:SHOWN]))
    denied = r.rows(f"SELECT rule, COUNT(*) AS n FROM act_rule_decisions WHERE plan_id IN ({marks}) AND verdict = 'deny' "
                    f"GROUP BY rule ORDER BY n DESC", tuple(f.ids))
    if denied:
        total = sum(d["n"] for d in denied)
        lines.append(f"Refused {total} time{'s' if total != 1 else ''}: "
                     + ", ".join(f"{d['rule']} ({d['n']})" for d in denied[:3]))
    return lines


def card_end(r: Reader, f: Found) -> str:
    """The end of a child's card plan, which never gets a delivered event: whose it is, when it handed back and when
    it took its stop order, from its ticket (plan 189); "" when the plan is no child's card plan."""
    rows = r.rows("SELECT body FROM pl_tickets WHERE sid = ? AND json_extract(body, '$.child.name') IS NOT NULL "
                  "ORDER BY at DESC LIMIT 1", (f.sid,))
    if not rows:
        return ""
    body = json.loads(rows[0]["body"] or "{}")
    role, taken = body.get("child") or {}, body.get("orderTaken") or {}
    said = ([f"handed back {when((body.get('handback') or {}).get('at'))}"] if (body.get("handback") or {}).get("at")
            else []) + ([f"stopped {when(taken.get('at'))}"] if taken.get("kind") == "stop" else [])
    return (f"Now: the card plan of child {role.get('name', '?')} (plan {role.get('plan', '?')}): "
            + ("; ".join(said) if said else "still open, no handback yet"))


def children_lines(ledger: str | Path, f: Found, r: Reader) -> list[str]:
    """One line per child of the plan: its last state, and whether its own record is in the memory, or its copy."""
    rows = r.rows(f"SELECT name, state, round, model FROM pl_children WHERE plan_id IN ({','.join('?' * (len(f.ids) + 1))})"
                  " ORDER BY at, rowid", (f.number, *f.ids))
    last: dict[str, sqlite3.Row] = {}
    for row in rows:
        last[row["name"]] = row
    if not last:
        return []
    crew = crew_of(r, f) if f.where == "ledger" else {}
    memory = memory_of(ledger)
    lines = [f"Children ({len(last)}):"]
    for name, row in last.items():
        line = f"- {name}: {row['state']}, round {row['round']}, {row['model'] or '?'}; "
        own = own_record(memory, name, f) if memory.is_file() else ""
        if own:
            lines.append(line + f"its own record is in the memory (its plan {own})")
            continue
        held = (crew.get(name) or {}).get("stored") or {}
        if held.get("fileId"):
            fetch.expect(Path(ledger).parent, [{"fileId": held["fileId"], "child": name, "title": held.get("title", "")}])
            lines.append(line + f"its own record is not in the memory: download its copy {held.get('title', '')} with "
                         f"download_file_content {json.dumps({'fileId': held['fileId']})}; the hook joins it")
        else:
            lines.append(line + "its own record is not in the memory, and this ledger knows no copy of it")
    return lines


def crew_of(r: Reader, f: Found) -> dict[str, Any]:
    """The crew of the plan's newest ticket in the ledger (each child's entry, with its stored copy)."""
    marks = ",".join("?" * len(f.ids))
    rows = r.rows(f"SELECT body FROM pl_tickets WHERE CAST(json_extract(body, '$.rootId') AS INTEGER) = ? OR "
                  f"CAST(json_extract(body, '$.plan.id') AS INTEGER) IN ({marks}) ORDER BY at DESC LIMIT 1",
                  (f.number, *f.ids))
    return (json.loads(rows[0]["body"]).get("crew") or {}) if rows else {}


def own_record(memory: Path, name: str, f: Found) -> str:
    """The desk id of a child's own plan in the memory, when its ticket there names it as this plan's child; "" if none."""
    r = Reader(memory)
    sids = [x["sid"] for x in r.rows(
        "SELECT DISTINCT sid FROM pl_tickets WHERE json_extract(body, '$.child.name') = ? AND "
        "CAST(json_extract(body, '$.child.plan') AS INTEGER) = ? AND json_extract(body, '$.child.parent') = ?",
        (name, f.number, f.sid))]
    for sid in sids:
        desks = r.rows("SELECT plan_id FROM pl_plan_events WHERE sid = ? AND event = 'approved' ORDER BY at LIMIT 1", (sid,))
        if desks:
            return desks[0]["plan_id"]
    return ""


def copy_number(title: str) -> int:
    """A ledger copy's number, the last part of its name (parent-close-2026-11-30-0508-260.db.xz is 260): the ledger's
    own count of its copies, so the highest is the newest; 0 when the name has none.

    Args:
        title: the copy's file name.

    Returns:
        The number.
    """
    found = COPY_NUMBER.search(title)
    return int(found.group(1)) if found else 0


def folder_answer(port: PlanStore, number: int, fid: str, title: str) -> str:
    """What to do for one plan folder of the store: its close copy (named and expected); else, until its copies were
    searched newest first, that search (plan 192: copies kept from a search with no order may lack the close copy);
    else its newest copy (plan 191); else that it holds no copy.

    Args:
        port: the ledger port (its path, and the store's kept folders, copies and searches).
        number: the plan number.
        fid: the folder's Drive id.
        title: the folder's name (P<number>-...).

    Returns:
        One sentence for the model.
    """
    kept = sorted((c for c in storeplans.copies(port) if c["parent"] == fid),
                  key=lambda c: (copy_number(c["title"]), c["title"]))
    closes = [c for c in kept if c["title"].startswith(("plan-close", "parent-close"))]
    searched = storeplans.searched(port, fid)
    if closes or (kept and searched):
        c, which = (closes[-1], "its copy") if closes else (kept[-1], "no close copy of it (it may be open still); "
                                                                      "its newest copy")
        fetch.expect(Path(port.path).parent, [{"fileId": c["id"], "child": f"plan {number}", "title": c["title"]}])
        return (f"The store holds {which} {c['title']}: download_file_content {json.dumps({'fileId': c['id']})} "
                f"(in {title}); the hook joins it into the memory; then ask lookback.plan again.")
    if searched:
        return f"The store's folder {title} shows no ledger copy of it."
    query = {"query": f"'{fid}' in parents and '{store.folder()}' in ancestors", "orderBy": "modifiedTime desc",
             "pageSize": storeplans.SHOWN, "excludeContentSnippets": True}  # newest first: the close copy is newest
    return (f"The store has its folder {title}: search it for its copies with search_files {json.dumps(query)}; the "
            "harness keeps the copies it shows; then ask lookback.plan again.")


def others(port: PlanStore, number: int) -> list[str]:
    """Another session's plans of a number this ledger holds too (plan 192: two sessions may take one number): each
    kept store folder of the number that is not this ledger's own, with its copy or its search (folder_answer).

    Args:
        port: the ledger port.
        number: the plan number.

    Returns:
        One line per such folder; [] when there is none.
    """
    own = storeplans.own_folders(port)
    return [f"Another session's plan {number} is in the store, folder {f['title']}: "
            + folder_answer(port, number, f["id"], f["title"])
            for f in storeplans.plan_folders(port, number) if f["id"] not in own]


def missing(port: PlanStore, number: int) -> str:
    """The answer for a plan in neither the ledger nor the memory: for each of its store folders, its copy or the search
    to make (folder_answer), else the store search that shows the plan folders.

    Args:
        port: the ledger port (its path, and the store's kept folders and copies).
        number: the plan number asked.

    Returns:
        The lines for the model.
    """
    head = f"Plan {number} is in neither this ledger nor the memory."
    folders = storeplans.plan_folders(port, number)
    if folders:
        return " ".join([head] + [folder_answer(port, number, f["id"], f["title"]) for f in folders])
    if not store.folder():
        return f"{head} And no store folder is set (HARNESS_DRIVE_FOLDER), so no copy of it can be found."
    return (f"{head} Search the store's plan folders first: {storeplans.search_call()}; the harness keeps what it shows; "
            "then ask lookback.plan again.")
