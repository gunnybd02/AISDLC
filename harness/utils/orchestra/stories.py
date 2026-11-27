"""The children of a plan, as their stories: the data of the children page (report children, templates/children.html).

- collect(port, plan) reads the story of each child (pl_children, in order), its working time (costrange.worked) and its
  cost (costrange.kid_cost), and gives {title, plan, count, total_usd, total_minutes, children}. Each child is {name,
  model, last_state, rounds, first, last, minutes, usd, story}: model the newest model its rows name; rounds the most
  sends back; first and last the UTC times of its first and last rows; minutes its working time; usd its platform
  cost, else the list price of its usage; story its rows in order, as [{what, rnd, when}].
- collect writes nothing: the page is filled by utils/report/page.py from the template.
- A plan with no children is refused, naming its number (ValueError)."""
from __future__ import annotations

from typing import Any

from harness.utils.ledger import costrange, costs

MINUTE = 60000


def story(port: Any, plan: int, name: str) -> list[dict[str, Any]]:
    """A child's rows of pl_children, in order: [{what, rnd, when}] (what the state, rnd the round, when UTC text)."""
    rows = port.rows("SELECT state, round, at FROM pl_children WHERE plan_id = ? AND name = ? ORDER BY at, rowid",
                     (plan, name))
    return [{"what": r["state"] or "", "rnd": int(r["round"] or 0), "when": costrange.stamp(int(r["at"] or 0))}
            for r in rows]


def child(port: Any, plan: int, name: str) -> tuple[dict[str, Any], float]:
    """One child's page row, and its working time in ms (kept apart so the plan's total adds up unrounded)."""
    rows = story(port, plan, name)
    stretches = costrange.worked(port, plan, name)
    ms = sum(b - a for a, b in stretches)
    usage, cost = costrange.kid_cost(port, plan, name)
    usd = cost if cost is not None else costs.totals(usage)["usd"]
    model = next((r["model"] for r in reversed(port.rows(
        "SELECT model FROM pl_children WHERE plan_id = ? AND name = ? ORDER BY at, rowid", (plan, name))) if r["model"]), "")
    return {
        "name": name, "model": model or "", "last_state": rows[-1]["what"], "rounds": max(r["rnd"] for r in rows),
        "first": rows[0]["when"], "last": rows[-1]["when"], "minutes": round(ms / MINUTE, 1), "usd": round(usd, 6),
        "story": rows}, ms


def collect(port: Any, plan: int) -> dict[str, Any]:
    """The children page's data for a plan, read only.

    Args:
        port: the ledger port.
        plan: the plan's number.

    Returns:
        {title, plan, count, total_usd, total_minutes, children}; children in the order the story first names them.

    Raises:
        ValueError: the plan has no children (its number named).
    """
    names = costs.children_of(port, plan)
    if not names:
        raise ValueError(f"plan {plan} has no children: there is no story to report")
    pairs = [child(port, plan, name) for name in names]
    return {
        "title": f"Children of plan {plan}", "plan": plan, "count": len(pairs),
        "total_usd": round(sum(c["usd"] for c, _ in pairs), 6),
        "total_minutes": round(sum(ms for _, ms in pairs) / MINUTE, 1),
        "children": [c for c, _ in pairs]}
