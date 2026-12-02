"""Toolstats (plan 227): the tool calls of the sessions the ledger and the memory hold, in one read: per session (named by
its title note when one is kept), per tool and per day, with how many of its judged calls the gate refused and how
many it asked about (the gate span's decision). A row held by both (a copy of this ledger joined into the memory)
counts once, by its uid; a table a memory made before it lacks is read as empty."""
from __future__ import annotations

import sqlite3
import time
from collections import Counter, defaultdict
from typing import Any, Optional

from harness.utils.sessions import names, rules
from harness.utils.shapes import PlanStore

CALLS = "SELECT uid, sid, tool, at FROM act_tool_calls"
GATES = ("SELECT uid, sid, json_extract(attrs, '$.decision') IN ('deny', 'block') AS stopped, "
         "json_extract(attrs, '$.decision') = 'ask' AS held FROM pl_spans "
         "WHERE json_extract(attrs, '$.decision') IS NOT NULL")
TITLES = "SELECT sid, text FROM pl_notes WHERE kind = ? ORDER BY at"
TOP = 20  # the sessions listed, most calls first


def rows(con: sqlite3.Connection, sql: str, args: tuple = ()) -> list[tuple]:
    """A query's rows; [] when its table is not there (an older memory)."""
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.OperationalError:
        return []


def read(port: PlanStore) -> tuple[dict[str, tuple], dict[str, tuple], dict[str, str]]:
    """The calls, the gate decisions and the session titles of the ledger and the memory, each row once by uid.

    Args:
        port: the ledger port.

    Returns:
        ({uid: (sid, tool, at)}, {uid: (sid, refused, asked)}, {sid: its newest title}).
    """
    mem = rules.memory(port)

    def look(con: sqlite3.Connection) -> tuple[dict[str, tuple], dict[str, tuple], dict[str, str]]:
        """Read all three on the ledger's connection and the memory."""
        calls, gates, titles = {}, {}, {}
        for source in [con] + ([mem] if mem else []):
            for uid, sid, tool, at in rows(source, CALLS):
                calls.setdefault(uid or f"{sid}:{tool}:{at}", (sid, tool, at))
            for uid, sid, stopped, held in rows(source, GATES):
                gates.setdefault(uid, (sid, bool(stopped), bool(held)))
            titles.update({sid: text for sid, text in rows(source, TITLES, (names.TITLE,)) if sid})
        return calls, gates, titles
    try:
        return port.read(look) or ({}, {}, {})
    finally:
        if mem:
            mem.close()


def day(at: Any) -> str:
    """The UTC day of a time in ms, as 2026-12-02; "?" when unknown."""
    return time.strftime("%Y-%m-%d", time.gmtime(int(at) / 1000)) if at else "?"


def analyze(port: PlanStore, top: int = TOP) -> dict[str, Any]:
    """The tool numbers of a report.

    Args:
        port: the ledger port.
        top: how many sessions are listed, most calls first.

    Returns:
        {calls, sessions, tools, days, refused, asked}: the totals; per session its title, calls, refused, asked,
        first and last day and its three most used tools; the calls per tool and per day.
    """
    calls, gates, titles = read(port)
    per: dict[str, Counter] = defaultdict(Counter)
    spans: dict[str, list[str]] = defaultdict(list)
    for sid, tool, at in calls.values():
        per[sid][tool] += 1
        spans[sid].append(day(at))
    stopped = Counter(sid for sid, refused, _ in gates.values() if refused)
    held = Counter(sid for sid, _, asked in gates.values() if asked)
    sessions = sorted(({"sid": sid, "title": titles.get(sid, ""), "calls": sum(c.values()), "refused": stopped[sid],
                        "asked": held[sid], "first": min(spans[sid]), "last": max(spans[sid]),
                        "tools": [t for t, _ in c.most_common(3)]} for sid, c in per.items()),
                      key=lambda s: -s["calls"])
    return {"calls": len(calls), "refused": sum(stopped.values()), "asked": sum(held.values()),
            "sessions": sessions[:top], "all_sessions": len(sessions),
            "tools": dict(Counter(tool for _, tool, _ in calls.values()).most_common()),
            "days": dict(sorted(Counter(day(at) for _, _, at in calls.values()).items()))}


def text(found: dict[str, Any], tools: Optional[int] = 10) -> list[str]:
    """The tool numbers as markdown lines: the totals, the sessions and the most used tools."""
    lines = [f"Tool calls: {found['calls']} in {found['all_sessions']} sessions; refused {found['refused']}, asked "
             f"{found['asked']}.", "", "| Session | Calls | Refused | Asked | Days | Most used |",
             "| --- | --- | --- | --- | --- | --- |"]
    for s in found["sessions"]:
        name = s["title"] or s["sid"][:8]
        lines.append(f"| {name} | {s['calls']} | {s['refused']} | {s['asked']} | {s['first']} to {s['last']} | "
                     f"{', '.join(s['tools'])} |")
    lines += ["", "| Tool | Calls |", "| --- | --- |"]
    lines += [f"| {tool} | {n} |" for tool, n in list(found["tools"].items())[:tools]]
    return lines
