"""Project (plan 229): the one owner of a project report's data. core picks the core results the model tells the user
(the same seven every time); collect turns the three parts (the history of repostats, the tool calls of toolstats, the
store of storestats) into the flat rows templates/project.html fills from, and keeps the parts whole beside them, so
project.json holds everything the page shows and more."""
from __future__ import annotations

from typing import Any

from harness.utils.report import repostats, storestats

TITLE = "Project report"
TOOLS_SHOWN = 12  # tools in the page's bar list, most calls first


def num(value: float) -> str:
    """A count as the page writes it: 3, 3.5."""
    return f"{value:g}"


def core(history: dict[str, Any], tools: dict[str, Any], store: dict[str, Any]) -> list[dict[str, str]]:
    """The core results of a report, in one order.

    Args:
        history: what repostats.analyze gave.
        tools: what toolstats.analyze gave.
        store: what storestats.analyze gave.

    Returns:
        Seven {label, value, note}: PRs, features, files and core files per code feature, the most touched file, tool
        calls, the store.
    """
    p, f = history["prs"], history["features"]
    top = history["top"][0] if history["top"] else {"file": "none", "features": 0, "share": 0}
    return [
        {"label": "PRs merged", "value": str(p["count"]), "note": f"{p['skipped']} left out as tests or skips"},
        {"label": "Features (plans)", "value": str(f["count"]),
         "note": f"{f['code']} with code, {f['docs_only']} docs only"},
        {"label": "Files per code feature", "value": num(f["files"]["median"]),
         "note": f"median; p90 {num(f['files']['p90'])}, max {num(f['files']['max'])}"},
        {"label": "Core files per code feature", "value": num(f["core"]["median"]),
         "note": f"median; {f['at_most_4']} of {f['code']} code features touch 4 files or fewer"},
        {"label": "Most touched file", "value": top["file"],
         "note": f"in {top['features']} code features ({top['share']}%)"},
        {"label": "Tool calls", "value": str(tools["calls"]),
         "note": f"in {tools['all_sessions']} sessions; refused {tools['refused']}, asked {tools['asked']}"},
        {"label": "Store", "value": f"{store['copies']} copies",
         "note": f"{store['loaded']} in the memory, {store['own']} this session's own, {store['missing']} missing"},
    ]


def bars(counts: dict[str, float], key: str, value: str) -> list[dict[str, Any]]:
    """Rows of a bar list: each name, its value as written, and its bar's width against the largest.

    Args:
        counts: {name: value} in the order shown.
        key: the name's key in a row.
        value: the value's key in a row.

    Returns:
        [{key, value, bar}], bar a whole percent.
    """
    most = max(counts.values(), default=0) or 1
    return [{key: name, value: num(n), "bar": round(100 * n / most)} for name, n in counts.items()]


def collect(repo: str, branch: str, made: str, history: dict[str, Any], tools: dict[str, Any],
            store: dict[str, Any]) -> dict[str, Any]:
    """The data of templates/project.html.

    Args:
        repo: the clone the history was read from.
        branch: the branch whose merges count.
        made: when the report was made, as UTC text.
        history: what repostats.analyze gave.
        tools: what toolstats.analyze gave.
        store: what storestats.analyze gave.

    Returns:
        Flat rows for each part of the page (tiles, per, roles, top, weeks, sessions, tools, days, kinds), the lines
        it shows, and the three parts whole under parts.
    """
    p, f = history["prs"], history["features"]
    per = [("files / PR", p["files"]), ("commits / PR", p["commits"]), ("files / code feature", f["files"]),
           ("core files / code feature", f["core"]), ("PRs / code feature", f["prs"]),
           ("commits / code feature", f["commits"])]
    return {
        "title": TITLE, "repo": repo, "branch": branch, "made": made, "note": history["note"],
        "left_out": repostats.skipped_lines(history["skipped"])[-1], "store_line": storestats.text(store)[0],
        "tiles": core(history, tools, store),
        "per": [{"per": label, "median": num(s["median"]), "p90": num(s["p90"]), "max": num(s["max"])}
                for label, s in per],
        "roles": [{"name": name, "touches": v["touches"], "features": v["features"]}
                  for name, v in history["roles"].items()],
        "top": [{"file": t["file"], "features": t["features"], "share": t["share"]} for t in history["top"]],
        "weeks": bars(history["weeks"], "week", "median"),
        "sessions": [{"name": s["title"] or s["sid"][:8], "calls": s["calls"], "refused": s["refused"],
                      "asked": s["asked"], "days": f"{s['first']} to {s['last']}", "used": ", ".join(s["tools"])}
                     for s in tools["sessions"]],
        "tools": bars(dict(list(tools["tools"].items())[:TOOLS_SHOWN]), "tool", "calls"),
        "days": bars(tools["days"], "day", "calls"),
        "kinds": [{"kind": k, "count": n} for k, n in store["kinds"].items()],
        "parts": {"history": history, "tools": tools, "store": store},
    }
