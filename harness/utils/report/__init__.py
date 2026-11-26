"""Report pages: a generic filler (page.py) writes a page from a template and a data dict, with no model.

The first template is the MR cost page (templates/mr_cost.html). mr_cost() turns the rows of costs.report into its
data; write() puts the page and its data in .harness-export/report of a folder."""
from __future__ import annotations

from typing import Any

from harness.utils.ledger.costpage import day
from harness.utils.report.page import PageError, render, write

__all__ = ["PageError", "mr_cost", "render", "write"]


def mr_cost(rows: list[dict[str, Any]], title: str = "MR cost report") -> dict[str, Any]:
    """The data of the cost page, from the rows of costs.report (each row once).

    Returns:
        {title, from, to, count, parent_usd, child_usd, usd, rows: [one dict per row], days: [{day, parent_usd,
        child_usd, usd}]}; the dates are YYYY-MM-DD (UTC), "" for none.
    """
    out_rows, by_day = [], {}
    for r in rows:
        date = day(r["at"])
        p, c = r["parent"], r["kid"]
        row = {"mr": r["mr"], "date": date, "title": r["title"], "mode": r["mode"],
               "plan": "" if r["plan"] is None else r["plan"], "child": r["child"],
               "task": (r["title"] + " " + r["child"]).lower()}
        for prefix, t in (("p_", p), ("c_", c)):
            row[prefix + "in"] = t["tokens"].get("input", 0)
            row[prefix + "out"] = t["tokens"].get("output", 0)
            row[prefix + "read"] = t["tokens"].get("cache_read", 0)
            row[prefix + "write"] = t["tokens"].get("cache_write", 0)
            row[prefix + "tools"] = t["toolCalls"]
            row[prefix + "usd"] = round(t["usd"], 6)
        row["usd"] = round(r["usd"], 6)
        out_rows.append(row)
        d = by_day.setdefault(date, {"day": date, "parent_usd": 0.0, "child_usd": 0.0, "usd": 0.0})
        d["parent_usd"] += p["usd"]
        d["child_usd"] += c["usd"]
        d["usd"] += r["usd"]
    days = [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in by_day[d].items()} for d in sorted(by_day)]
    dates = [row["date"] for row in out_rows if row["date"]]
    return {"title": title, "from": min(dates, default=""), "to": max(dates, default=""), "count": len(out_rows),
            "parent_usd": round(sum(r["parent"]["usd"] for r in rows), 6),
            "child_usd": round(sum(r["kid"]["usd"] for r in rows), 6),
            "usd": round(sum(r["usd"] for r in rows), 6), "rows": out_rows, "days": days}
