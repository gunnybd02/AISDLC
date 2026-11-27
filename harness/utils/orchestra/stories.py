"""stories: the children of one plan, one row each with its story, for report.children. collect(port, plan) reads the
story of each child (pl_children), its working time (costrange.worked) and its cost (costrange.kid_cost). It writes
nothing and asks no model; the page is filled from templates/children.html by utils/report/page.py.

- collect(port, plan) gives {title, plan, count, usd, minutes, children}. A child is {name, model, state, rounds, first,
  last, minutes, usd, story}: state and rounds are its last story row's; first and last are its first and last rows'
  times in UTC text; minutes is its working time (costrange.worked); usd is its platform cost, else its usage's list
  price; story is each row in order: {state, round, model, at}.
- A plan with no story has no children: children is [] and the count 0."""
from __future__ import annotations

from typing import Any

from harness.utils.ledger import costrange, costs


def minutes(stretches: list[tuple[int, int]]) -> float:
    """The working stretches (ms) as minutes, to one decimal place."""
    return round(sum(b - a for a, b in stretches) / 60000, 1)


def story(port: Any, plan: Any, child: str) -> list[dict[str, Any]]:
    """A child's story rows in order: {state, round, model, at} with at as UTC text."""
    rows = port.rows("SELECT state, round, model, at FROM pl_children WHERE plan_id = ? AND name = ? ORDER BY at, rowid",
                     (plan, child))
    return [{"n": n, "state": r["state"], "round": int(r["round"] or 0), "model": r["model"] or "",
             "at": costrange.stamp(int(r["at"] or 0))} for n, r in enumerate(rows, 1)]


def child(port: Any, plan: Any, name: str) -> dict[str, Any]:
    """One child's row: its story, its last state and rounds, its working minutes and its USD."""
    rows = story(port, plan, name)
    usage, cost = costrange.kid_cost(port, plan, name)
    usd = cost if cost is not None else costs.totals(usage)["usd"]
    models = [r["model"] for r in rows if r["model"]]
    last = rows[-1] if rows else {"state": "", "round": 0, "at": ""}
    return {"name": name, "model": models[-1] if models else "", "state": last["state"], "rounds": last["round"],
            "first": rows[0]["at"] if rows else "", "last": last["at"], "minutes": minutes(costrange.worked(port, plan, name)),
            "usd": round(usd, 6), "story": rows}


def collect(port: Any, plan: Any) -> dict[str, Any]:
    """The data of report.children for one plan: its children in the order they first appear in its story.

    Args:
        port: the ledger port (only read).
        plan: the parent plan's number.

    Returns:
        {title, plan, count, usd, minutes, children}.
    """
    children = [child(port, plan, name) for name in costs.children_of(port, plan)]
    return {"title": f"Children of plan {plan}", "plan": plan, "count": len(children),
            "usd": round(sum(c["usd"] for c in children), 6), "minutes": round(sum(c["minutes"] for c in children), 1),
            "children": children}
