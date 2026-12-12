"""Plan notes: what a plan's record kept besides its rows of proof, and its reviews.

A note (pl_notes) carries no plan id: a plan's notes are those its session kept from its first approval to its end
(delivered or dropped; now while it runs), and each mr.merged note of its desk at any time. The kinds the harness keeps
for its own work (shell.before, fill.call, store.path...) are counted, not shown. A review is the model's short judgment
of a closed plan, kept by ledger.annotate (unit plan, ref its desk id, name review), marked as the model's and read by no
gate; every close answer asks for one (review_call), as the user chose. Read only."""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from harness.utils.ledger import story

SHOWN = ("mr.merged", "order.sent", "child.comment", "child.cost", "ci.result", "proof.test", "talk.said",
         "store.uploaded", "tidy.shown")
EACH = 4  # notes shown of one kind


def review_call(desk: str, number: int) -> str:
    """The words a close answer adds: write one short review of the plan with ledger.annotate.

    Args:
        desk: the plan's desk id.
        number: its plan number.

    Returns:
        One line.
    """
    args = {"unit": "plan", "ref": desk, "name": "review", "identifier": f"plan-{number}",
            "label": "went well | mixed | went badly", "score": "<0 to 1>",
            "explanation": "<one line: what went well, what was refused, what was found>"}
    call = ", ".join(f"{key}={json.dumps(value)}" for key, value in args.items())
    return (f"Review: write one short review of plan {number} from what you saw (lookback.notes shows it later): "
            f"ledger_write.annotate({call}), the label one of the three, the score a number.")


def line_of(kind: str, target: str, key: str, text: str) -> str:
    """One note in a few words, never its raw JSON."""
    try:
        body = json.loads(text or "{}")
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    if kind == "mr.merged":
        return f"#{body.get('number', key)} {str(body.get('title', ''))[:60]}"
    if kind == "order.sent":
        return f"{body.get('kind', '?')} round {key} to {target}"
    if kind == "child.comment":
        return f"{body.get('from', key)} ({str(body.get('url', target))[-40:]})"
    if kind == "child.cost":
        return f"{target}: ${float(body.get('cost_usd') or 0):.2f}"
    if kind == "ci.result":
        return f"{target} {body.get('state', str(key).rsplit(':', 1)[-1])}"
    if kind == "talk.said":
        return f"{key} ({body.get('from', '')})"
    return str(target)[:70]


def window(r: story.Reader, f: story.Found) -> tuple[int, int]:
    """(start, end) in ms of a plan's life: its first approval, and its delivery or drop (now while it runs)."""
    events = r.rows("SELECT event, at FROM pl_plan_events WHERE plan_id = ? ORDER BY n", (f.desk,))
    start = next((e["at"] for e in events if e["event"] == "approved"), 0)
    end = next((e["at"] for e in events if e["event"] in ("delivered", "dropped")), 0)
    return int(start or 0), int(end or time.time() * 1000)


def notes(ledger: str | Path, found: list[story.Found]) -> str:
    """The notes of the first plan found, by kind in a few words each, and its reviews.

    Args:
        ledger: the ledger's path.
        found: story.find's answer, not empty.

    Returns:
        The lines for the model.
    """
    f = found[0]
    r = story.Reader(f.path)
    start, end = window(r, f)
    rows = r.rows("SELECT kind, target, key, text FROM pl_notes WHERE sid = ? AND at BETWEEN ? AND ? ORDER BY at, rowid",
                  (f.sid, start, end))
    merged = [m for m in r.rows("SELECT kind, target, key, text FROM pl_notes WHERE kind = 'mr.merged' ORDER BY at")
              if json.loads(m["text"] or "{}").get("desk") == f.desk and m not in rows]
    shown: dict[str, list[str]] = {}
    hidden: Counter[str] = Counter()
    for n in list(rows) + merged:
        if n["kind"] in SHOWN:
            shown.setdefault(n["kind"], []).append(line_of(n["kind"], n["target"] or "", n["key"] or "", n["text"] or ""))
        else:
            hidden[n["kind"]] += 1
    revs = r.rows("SELECT items FROM pl_plan_revs WHERE plan_id = ? ORDER BY rev DESC LIMIT 1", (f.desk,))
    title = json.loads(revs[0]["items"]).get("title", "") if revs else ""
    lines = [f'Notes of plan {f.number} "{title}" ({f.desk}), kept by its session from {story.when(start)} to '
             f"{story.when(end)} (read from the {f.where}):"]
    for kind, said in shown.items():
        lines.append(f"- {kind} ({len(said)}): " + "; ".join(dict.fromkeys(said[:EACH]))
                     + (" ..." if len(said) > EACH else ""))
    if not shown:
        lines.append("- none of the kinds a reader looks at (merges, orders, child comments, costs, CI, tests, copies)")
    if hidden:
        lines.append("Also kept, not shown: " + ", ".join(f"{k} {n}" for k, n in hidden.most_common(6)))
    lines += reviews(r, f)
    return "\n".join(lines)


def reviews(r: story.Reader, f: story.Found) -> list[str]:
    """The reviews of a plan (annotations on unit plan with its desk id or number), or the call that writes one."""
    rows = r.rows("SELECT name, label, score, explanation, annotator, at FROM pl_annotations WHERE unit = 'plan' AND ref "
                  "IN (?, ?) ORDER BY at", (f.desk, str(f.number)))
    if not rows:
        return ["Reviews: none yet. " + review_call(f.desk, f.number)]
    return [f"Reviews ({len(rows)}):"] + [
        f"- {a['name']} by {a['annotator']} {story.when(a['at'])}: {a['label'] or ''}"
        + (f", score {a['score']}" if a["score"] is not None else "") + (f": {a['explanation']}" if a["explanation"] else "")
        for a in rows]
