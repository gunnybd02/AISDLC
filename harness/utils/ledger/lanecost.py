"""Lane cost: a lane's tokens are in its own transcript, beside the session's:
<the folder of the session's transcript>/<session>/subagents/agent-<agent id>.jsonl, as Claude Code keeps it (seen on
2026-11-30). The record port reads its new lines into the usage rows of the lane's key at each call of the bound lane
(usage.read_new, a message counted once however often it is read), so the lane's handback carries its tokens in its
Usage line (usage.handback_line), and look-back and the cost page count them as a child's: use gives them first
(costs.child_use), so no comment is needed. A lane whose transcript is not found keeps no usage: its cost then reads
"no usage kept"."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Optional

from harness.utils.contracts import Event
from harness.utils.ledger import usage
from harness.utils.orchestra import lanes


def transcript_of(transcript: str, parent: str, agent: str) -> Optional[Path]:
    """The transcript of a subagent: the hook's transcript_path when it is the subagent's own, else the file beside the
    session's transcript.

    Args:
        transcript: the transcript_path the hook was given ("" when none).
        parent: the parent's session id.
        agent: the subagent's agent_id.

    Returns:
        The file; None when it is not there.
    """
    if not transcript or not agent:
        return None
    path = Path(transcript)
    own = f"agent-{agent}.jsonl"
    found = path if path.name == own else path.parent / parent / "subagents" / own
    return found if found.is_file() else None


def read(con: sqlite3.Connection, event: Event) -> int:
    """Keep the new usage of a bound lane's transcript in the lane's own rows.

    Args:
        con: the connection of the transaction.
        event: the hook call, routed (its session the lane's key when its agent is bound).

    Returns:
        The messages newly kept; 0 for a call of no lane, or a transcript that is not found or cannot be read.
    """
    if not lanes.is_lane(event.session) or not event.agent:
        return 0
    path = transcript_of(event.transcript, lanes.parent_of(event.session), event.agent)
    if path is None:
        return 0
    try:
        return usage.read_new(con, event.session, path, main=False)
    except OSError:
        return 0


def use(port: Any, plan: Any, child: str) -> Optional[dict[str, Any]]:
    """A lane's own usage: the token rows and tool calls the ledger keeps under its key, read from its whole
    transcript, so its cost needs no handback comment. The key is the sid of its card in pl_children.

    Args:
        port: the ledger port, or a reader of a copy (rows).
        plan: the plan's number.
        child: the card's name.

    Returns:
        {tokens: {model: {token type: n}}, toolCalls}; None for a card that ran as no lane, or a lane with no token row.
    """
    keys = sorted({str(r["sid"] or "") for r in port.rows(
        "SELECT DISTINCT sid FROM pl_children WHERE plan_id = ? AND name = ?", (plan, child))} - {""})
    keys = [k for k in keys if lanes.is_lane(k)]
    if not keys:
        return None
    parts: list[str] = []
    args: list[Any] = []
    for key in keys:
        lo, hi = _window(port, plan, key)
        cond, vals = "sid = ?", [key]
        if lo is not None:
            cond += " AND at >= ?"
            vals.append(lo)
        if hi is not None:
            cond += " AND at < ?"
            vals.append(hi)
        parts.append(f"({cond})")
        args += vals
    where = " OR ".join(parts)
    rows = port.rows("SELECT model, token_type AS kind, SUM(tokens) AS n FROM pl_usage WHERE " + where +
                     " GROUP BY model, token_type", tuple(args))
    if not rows:
        return None
    tokens: dict[str, dict[str, int]] = {}
    for r in rows:
        tokens.setdefault(r["model"] or "", {})[r["kind"]] = r["n"]
    calls = port.rows("SELECT COUNT(*) AS n FROM act_tool_calls WHERE " + where, tuple(args))[0]["n"]
    return {"tokens": tokens, "toolCalls": calls}


def _window(port: Any, plan: Any, key: str) -> tuple[Optional[int], Optional[int]]:
    """The span of a lane key that is this plan's: from its opening of the key until the next opening by another plan.
    A bound is None when no other plan opened the key on that side, so a key opened once counts all its rows."""
    mine = [r["at"] for r in port.rows(
        "SELECT at FROM pl_children WHERE plan_id = ? AND sid = ?", (plan, key)) if r["at"] is not None]
    if not mine:
        return None, None
    start = min(mine)
    others = [r["at"] for r in port.rows(
        "SELECT at FROM pl_children WHERE plan_id <> ? AND sid = ?", (plan, key)) if r["at"] is not None]
    lo = start if any(t < start for t in others) else None
    later = [t for t in others if t > start]
    return lo, (min(later) if later else None)
