"""Cost range: the mr_cost data for a UTC time range, from the live ledger or from the memory ledger.join made from
Drive copies (docs/12-ledger.md). It asks no model: it reads rows and adds numbers.

- collect(port, start, end, memory) gives {title, from, to, count, parent_usd, child_usd, usd, rows, days}; start and
  end are UTC times in ms, both inside the range.
- A parent's tokens and tool calls count only when spent in the range (each message's own time, each call's own time).
  A row is listed when it has cost in the range.
- A child's cost is its whole platform record (childcost.record), with its tool calls as costs.report gives (its
  handback's or kept copy's); with no record, the handback's or copy's usage as costs.report gives. It is spread over
  the time the child worked: from each running, rejected or answered row of its story to the next row (worked): its
  handback or question at GitHub's time when the doorbell heard it (plan 126), else the parent's check; cut at
  midnight UTC and at the range's ends (shares). Each day and the range take their part, and the parts of all time add
  up to the whole. A child with no working time counts whole on the day its story began.
- A plan's own cost lands on the same row as in costs.report: its last MR that is not a child's.
- With memory true the rows are read, read only, from the memory beside the ledger (join.memory_of), never the ledger.
- A row: mr, date, title, mode, plan, child, task, p_in, p_out, p_read, p_write, p_tools, p_usd, c_in, c_out, c_read,
  c_write, c_tools, c_usd, usd. A day: day, parent_usd, child_usd, usd (UTC)."""
from __future__ import annotations

import sqlite3
import time
from typing import Any

from harness.utils.ledger import childcost, costs
from harness.utils.ledger.db import LedgerError
from harness.utils.ledger.join import memory_of

DAY = "strftime('%Y-%m-%d', {at} / 1000, 'unixepoch')"
DAY_MS = 86400000
WORKING = ("running", "rejected", "answered")  # a child works from these rows to its story's next row


class MemoryPort:
    """A read-only view of the memory with the one method the cost readers use: rows(sql, args)."""

    def __init__(self, path: Any) -> None:
        """Name the memory that sits beside the ledger at path."""
        self.path = memory_of(path)

    def rows(self, sql: str, args: tuple | list = ()) -> list[dict[str, Any]]:
        """The rows of one read query on the memory, as {column: value}."""
        con = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(sql, tuple(args)).fetchall()]
        finally:
            con.close()


def day(ms: Any) -> str:
    """A time in ms as its UTC day (YYYY-MM-DD); empty for 0 or a bad value."""
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(int(ms) / 1000)) if int(ms) > 0 else ""
    except (ValueError, OverflowError, OSError):
        return ""


def stamp(ms: int) -> str:
    """A time in ms as UTC text, YYYY-MM-DD HH:MM UTC."""
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(int(ms) / 1000))


def merge(into: dict[str, Any], use: dict[str, Any]) -> None:
    """Add a usage to another, in place."""
    for model, kinds in use["tokens"].items():
        mine = into["tokens"].setdefault(model, {})
        for kind, n in kinds.items():
            mine[kind] = mine.get(kind, 0) + n
    into["toolCalls"] += use["toolCalls"]


def spent(port: Any, where: str, args: tuple, start: int, end: int, loose: bool = False) -> dict[str, dict[str, Any]]:
    """What turns and tool calls spent in the range, by UTC day: {day: usage}.

    Args:
        port: the ledger port (or the memory's).
        where: the condition on the turn's plan_id (t) and on the tool call's plan_id.
        args: its values.
        start, end: the range, ms.
        loose: True for what is tied to no plan (a usage with no turn counts).
    """
    join = "LEFT JOIN" if loose else "JOIN"
    out: dict[str, dict[str, Any]] = {}
    sql = (f"SELECT {DAY.format(at='u.at')} AS day, u.model AS model, u.token_type AS kind, SUM(u.tokens) AS n FROM pl_usage u "
           f"{join} pl_turns t ON t.sid = u.sid AND t.n = u.turn WHERE ({where.format(col='t.plan_id')}) "
           "AND u.at BETWEEN ? AND ? GROUP BY day, u.model, u.token_type")
    for r in port.rows(sql, (*args, start, end)):
        use = out.setdefault(r["day"], costs.empty())
        kinds = use["tokens"].setdefault(r["model"] or "", {})
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + r["n"]
    sql = (f"SELECT {DAY.format(at='at')} AS day, COUNT(*) AS n FROM act_tool_calls WHERE ({where.format(col='plan_id')}) "
           "AND at BETWEEN ? AND ? GROUP BY day")
    for r in port.rows(sql, (*args, start, end)):
        out.setdefault(r["day"], costs.empty())["toolCalls"] += r["n"]
    return out


def plan_spent(port: Any, info: dict[str, Any], start: int, end: int) -> dict[str, dict[str, Any]]:
    """What a plan's own session spent in the range, by day."""
    refs = info["refs"]
    return spent(port, "{col} IN (" + ",".join("?" * len(refs)) + ")", tuple(refs), start, end)


def loose_spent(port: Any, start: int, end: int) -> dict[str, dict[str, Any]]:
    """What turns and calls tied to no plan spent in the range, by day."""
    return spent(port, "{col} IS NULL OR {col} = 0", (), start, end, loose=True)


def worked(port: Any, plan: Any, child: str) -> list[tuple[int, int]]:
    """A child's working stretches in ms: from each running, rejected or answered row of its story to the next row (its
    'handed back' or 'asked' row when the doorbell heard it, else the parent's check); a stretch with no next row ends
    where it starts. A story with no such row gives its first row as one moment; a child with no story gives none."""
    story = port.rows("SELECT state, at FROM pl_children WHERE plan_id = ? AND name = ? ORDER BY at", (plan, child))
    times = [int(r["at"] or 0) for r in story]
    out = [(at, times[i + 1] if i + 1 < len(times) else at) for i, at in enumerate(times) if story[i]["state"] in WORKING]
    if not out and times:
        out = [(times[0], times[0])]
    return out


def shares(stretches: list[tuple[int, int]], start: int, end: int) -> dict[str, float]:
    """{UTC day: part of the whole} for the work inside the range start to end (ms, both inside).

    Each stretch is cut at midnight UTC and at the range's ends; a day's part is its working time over all the working
    time, so the parts of all time add up to 1. With no working time, the whole lies on the day of the first moment
    when that moment is in the range.
    """
    if not stretches:
        return {}
    total = sum(b - a for a, b in stretches)
    if total <= 0:
        at = stretches[0][0]
        return {day(at): 1.0} if start <= at <= end else {}
    out: dict[str, float] = {}
    for a, b in stretches:
        a, b = max(a, start), min(b, end + 1)  # end is the range's last ms
        while a < b:
            cut = min(b, (a // DAY_MS + 1) * DAY_MS)  # the next midnight UTC, or the stretch's end
            out[day(a)] = out.get(day(a), 0.0) + (cut - a) / total
            a = cut
    return out


def scaled(whole: dict[str, Any], part: float) -> dict[str, Any]:
    """A child's totals ({tokens, toolCalls, usd}) times its part in the range: counts rounded, USD to 6 places."""
    return {"tokens": {k: round(n * part) for k, n in whole["tokens"].items()}, "toolCalls": round(whole["toolCalls"] * part),
            "usd": round(whole["usd"] * part, 6)}


def kid_cost(port: Any, plan: Any, child: str) -> tuple[dict[str, Any], float | None]:
    """A child's usage and, when the platform's record is kept, its cost_usd (as costs.report reads it)."""
    kept = childcost.record(port, plan, child)
    if kept:
        handed = costs.child_use(port, plan, child) or costs.empty()
        return {**costs.split(kept), "toolCalls": handed["toolCalls"]}, round(kept["cost_usd"], 6)
    return costs.child_use(port, plan, child) or costs.empty(), None


def skeleton(port: Any) -> list[dict[str, Any]]:
    """The rows costs.report lists, with no cost yet: [{mr, title, mode, plan, child, at, days (parent by day), loose}]."""
    known = costs.plans(port)
    rows: list[dict[str, Any]] = []

    def add(mr: str, title: str, mode: str, plan: Any, child: str, at: int) -> dict[str, Any]:
        row = {"mr": mr, "title": title, "mode": mode, "plan": plan, "child": child, "at": at, "own": False}
        rows.append(row)
        return row

    for mr in costs.merged(port):
        plan, _via = costs.link(mr, known)
        kids = costs.children_of(port, plan) if plan is not None else []
        child = mr["child"] or (costs.LEAD.match(mr["name"] or mr["title"]) or [None, ""])[1]
        child = child if child in kids else ""
        add(mr["number"], mr["title"], costs.CHILD if child else costs.PARENT if kids else costs.SINGLE, plan, child, mr["at"])
    for number, info in known.items():
        own = [r for r in rows if r["plan"] == number and r["mode"] != costs.CHILD]
        kids = costs.children_of(port, number)
        if own:
            max(own, key=lambda r: r["at"])["own"] = True
        else:  # the plan's own row: its cost decides in collect whether it is listed
            add("", f"plan {number} (no MR)", costs.PARENT if kids else costs.SINGLE, number, "", info["at"])["own"] = True
        for name in kids:
            if not any(r["plan"] == number and r["child"] == name for r in rows):
                add("", f"{name} (no MR)", costs.CHILD, number, name, info["at"])
    add("", "no plan (turns tied to no plan)", costs.SINGLE, None, "", 0)["own"] = True
    return rows


def collect(port: Any, start: int, end: int, memory: bool = False) -> dict[str, Any]:
    """The mr_cost data for the UTC times start to end (ms).

    Args:
        port: the ledger port (its path names the memory too).
        start: first time of the range, ms.
        end: last time of the range, ms.
        memory: True to read the memory joined from Drive copies, not the live ledger.

    Returns:
        {title, from, to, count, parent_usd, child_usd, usd, rows, days}; days is [{day, parent_usd, child_usd, usd}].

    Raises:
        LedgerError: memory is true and there is no memory yet.
    """
    if memory:
        if not memory_of(port.path).is_file():
            raise LedgerError("there is no memory yet: join ledger copies first with run('ledger', 'join', {files})")
        port = MemoryPort(port.path)
    known = costs.plans(port)
    days: dict[str, dict[str, float]] = {}

    def bucket(key: str) -> dict[str, float]:
        return days.setdefault(key, {"parent_usd": 0.0, "child_usd": 0.0})

    out: list[dict[str, Any]] = []
    for r in skeleton(port):
        use, by_day = costs.empty(), {}
        if r["own"]:
            by_day = loose_spent(port, start, end) if r["plan"] is None else plan_spent(port, known[r["plan"]], start, end)
            for u in by_day.values():
                merge(use, u)
        kid, cost = costs.empty(), None
        part = shares(worked(port, r["plan"], r["child"]), start, end) if r["child"] else {}
        if part:
            kid, cost = kid_cost(port, r["plan"], r["child"])
        parent, whole = costs.totals(use), costs.totals(kid)
        if cost is not None:
            whole["usd"] = cost
        kids = scaled(whole, sum(part.values())) if part else whole
        if not (parent["tokens"] or parent["toolCalls"] or kids["tokens"] or kids["toolCalls"] or kids["usd"]):
            continue  # no cost in the range: not listed
        for d, u in by_day.items():
            bucket(d)["parent_usd"] += costs.totals(u)["usd"]
        for d, f in part.items():
            if d:
                bucket(d)["child_usd"] += whole["usd"] * f
        p, c = parent["tokens"], kids["tokens"]
        out.append({
            "mr": r["mr"], "date": day(r["at"]), "title": r["title"], "mode": r["mode"], "plan": r["plan"],
            "child": r["child"], "task": f"{r['title']} {r['child']}".strip().lower(),
            "p_in": p.get("input", 0), "p_out": p.get("output", 0), "p_read": p.get("cache_read", 0),
            "p_write": p.get("cache_write", 0), "p_tools": parent["toolCalls"], "p_usd": parent["usd"],
            "c_in": c.get("input", 0), "c_out": c.get("output", 0), "c_read": c.get("cache_read", 0),
            "c_write": c.get("cache_write", 0), "c_tools": kids["toolCalls"], "c_usd": kids["usd"],
            "usd": round(parent["usd"] + kids["usd"], 6)})
    parent_usd = round(sum(r["p_usd"] for r in out), 6)
    child_usd = round(sum(r["c_usd"] for r in out), 6)
    return {
        "title": f"MR cost {day(start)} to {day(end)}" if day(start) else f"MR cost up to {day(end)}",  # all time: no from day
        "from": stamp(start), "to": stamp(end), "from_ms": start, "to_ms": end, "count": len(out), "parent_usd": parent_usd, "child_usd": child_usd,
        "usd": round(parent_usd + child_usd, 6), "rows": out,
        "days": [{"day": d, "parent_usd": round(v["parent_usd"], 6), "child_usd": round(v["child_usd"], 6),
                  "usd": round(v["parent_usd"] + v["child_usd"], 6)} for d, v in sorted(days.items())]}
