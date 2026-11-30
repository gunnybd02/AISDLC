"""Plan cost (plan 188, Look-back step 5): what one plan cost at list prices, with the cost page's numbers.

The sums are costs.py's and childcost.py's, the owners of the cost page (report.mr_cost): the plan's own session's tokens
of the turns it was in (costs.plan_use, by its plan ids in the database it was found in: a copy's ids in the memory are
mapped), priced by costs.totals; each child's USD from the platform's record of its session (childcost.record) first,
else a lane's own token rows, its last handback's Usage line or a copy given once (costs.child_use). A plan found in the memory has no children
there. Read only."""
from __future__ import annotations

import json
from typing import Any

from harness.utils.ledger import childcost, costs, story


def numbers(f: story.Found) -> dict[str, Any]:
    """A plan's cost: {parent: totals, children: [{name, usd, from, tokens}], usd}.

    Args:
        f: the plan found (story.find).

    Returns:
        The numbers; USD rounded to 6 places, as the cost page rounds them.
    """
    r = story.Reader(f.path)
    parent = costs.totals(costs.plan_use(r, {"refs": f.ids}))
    kids = []
    for name in costs.children_of(r, f.number) if f.where == "ledger" else []:
        kept = childcost.record(r, f.number, name)
        if kept:
            kids.append({"name": name, "usd": round(kept["cost_usd"], 6), "from": "the platform's record of its session",
                         "tokens": costs.totals(costs.split(kept))["tokens"]})
            continue
        use = costs.child_use(r, f.number, name)
        done = costs.totals(use) if use else None
        kids.append({"name": name, "usd": done["usd"] if done else 0.0,
                     "from": "a lane's own rows, its last handback's Usage line or its kept copy" if done else "no usage kept",
                     "tokens": done["tokens"] if done else {}})
    return {"parent": parent, "children": kids, "usd": round(parent["usd"] + sum(k["usd"] for k in kids), 6)}


def cost(f: story.Found) -> str:
    """The cost of a plan in a few lines.

    Args:
        f: the plan found (story.find).

    Returns:
        The lines for the model.
    """
    got = numbers(f)
    revs = story.Reader(f.path).rows("SELECT items FROM pl_plan_revs WHERE plan_id = ? ORDER BY rev DESC LIMIT 1", (f.desk,))
    title = json.loads(revs[0]["items"]).get("title", "") if revs else ""
    own = got["parent"]
    words = ", ".join(f"{k} {n}" for k, n in sorted(own["tokens"].items())) or "no tokens kept"
    lines = [f'Cost of plan {f.number} "{title}" ({f.desk}), at list prices, read from the {f.where}:',
             f"- its own session: ${own['usd']:.2f} ({words}; {own['toolCalls']} tool calls)"]
    lines += [f"- child {k['name']}: ${k['usd']:.2f} ({k['from']})" for k in got["children"]]
    lines.append(f"Total: ${got['usd']:.2f}. The cost page (report.mr_cost) shows the same numbers by merged pull request.")
    return "\n".join(lines)
