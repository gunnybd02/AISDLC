"""Lanes (plan 195): the cards of a plan in mode orchestra own run as subagents of the parent session, one lane each
(.claude/docs/subagent-lanes-design.md). A lane is a session of its own in the ledger: its key is <parent>~<name> and
its ticket holds its child role and its card plan, so the plan code (the gate, verify, step_done, push, handback) works
per lane as it works per child session.

- key, is_lane, parent_of, name_of: the lane's key and its parts;
- bind, bound, agent_of: the subagent of a lane, kept as one note lane.agent (target the agent id, key the parent's
  session, text the lane's key), written once;
- routed: the hook judges and records a call of a subagent bound to a lane as the lane's session;
- stamp, as_caller: the MCP server is not told who calls, so the hook stamps a lane's caller into its call of the
  harness's run tool (updatedInput), and the server runs it for the lane's session; a caller the model wrote into
  any other call is taken off."""
from __future__ import annotations

import sqlite3
from dataclasses import replace
from typing import Any, Optional

from harness.utils.contracts import Event
from harness.utils.ledger.store import note
from harness.utils.shapes import PlanStore

SEP = "~"  # never in a Claude Code session id
AGENT = "lane.agent"
RUN = "mcp__harness__run"
CALLER = "caller"


class LaneError(ValueError):
    """A lane refuses; the message says why and what to do."""


def key(parent: str, name: str) -> str:
    """The lane's key: the session of its own it has in the ledger.

    Args:
        parent: the parent's session id.
        name: the lane's name (its card's).

    Returns:
        <parent>~<name>.
    """
    return f"{parent}{SEP}{name}"


def is_lane(sid: str) -> bool:
    """Whether a session id is a lane's key.

    Args:
        sid: a session id or a lane's key.

    Returns:
        True for a lane's key.
    """
    return SEP in (sid or "")


def parent_of(sid: str) -> str:
    """The parent's session of a lane's key; any other session id is its own parent.

    Args:
        sid: a session id or a lane's key.

    Returns:
        The parent's session id.
    """
    return sid.split(SEP, 1)[0] if is_lane(sid) else sid


def name_of(sid: str) -> str:
    """The lane's name in its key.

    Args:
        sid: a session id or a lane's key.

    Returns:
        The name; "" for a session id that is no lane's.
    """
    return sid.split(SEP, 1)[1] if is_lane(sid) else ""


def bound(port: PlanStore, parent: str, agent: str) -> str:
    """The lane a subagent of the parent's session is bound to.

    Args:
        port: the ledger port.
        parent: the parent's session id.
        agent: the subagent's agent_id.

    Returns:
        The lane's key; "" when the agent is bound to none.
    """
    if not parent or not agent:
        return ""
    rows = port.rows(f"SELECT text FROM pl_notes WHERE kind = '{AGENT}' AND target = ? AND key = ? ORDER BY at, rowid "
                     "LIMIT 1", (agent, parent))
    return rows[0]["text"] if rows else ""


def agent_of(port: PlanStore, lane: str) -> str:
    """The subagent bound to a lane.

    Args:
        port: the ledger port.
        lane: the lane's key.

    Returns:
        Its agent_id; "" before its take.
    """
    rows = port.rows(f"SELECT target FROM pl_notes WHERE kind = '{AGENT}' AND text = ? ORDER BY at, rowid LIMIT 1",
                     (lane,))
    return rows[0]["target"] if rows else ""


def bind(con: sqlite3.Connection, parent: str, name: str, agent: str, at: int) -> str:
    """Bind a subagent to a lane, once: a lane has one agent and an agent one lane.

    Args:
        con: the connection of the transaction.
        parent: the parent's session id.
        name: the lane's name.
        agent: the subagent's agent_id.
        at: the time in ms.

    Returns:
        The lane's key.

    Raises:
        LaneError: no agent, the lane has another agent, or the agent has another lane.
    """
    lane = key(parent, name)
    if not agent:
        raise LaneError("only a subagent takes a lane")
    held = con.execute(f"SELECT target FROM pl_notes WHERE kind = '{AGENT}' AND text = ? LIMIT 1", (lane,)).fetchone()
    if held:
        if held[0] == agent:
            return lane
        raise LaneError(f"lane {name} is taken by another subagent already")
    other = con.execute(f"SELECT text FROM pl_notes WHERE kind = '{AGENT}' AND target = ? AND key = ? LIMIT 1",
                        (agent, parent)).fetchone()
    if other:
        raise LaneError(f"this subagent works lane {name_of(other[0])} already")
    note(con, AGENT, agent, parent, lane, parent, at)
    return lane


def routed(port: PlanStore, event: Event) -> Event:
    """The event as the harness judges and records it: a call of a subagent bound to a lane is the lane's session;
    the parent's calls and an unbound subagent's stay the parent's.

    Args:
        port: the ledger port.
        event: the hook call.

    Returns:
        The event, its session the lane's key when its agent is bound.
    """
    if not event.agent or not event.session or is_lane(event.session):
        return event
    lane = bound(port, event.session, event.agent)
    return replace(event, session=lane) if lane else event


def stamp(event: Event) -> Optional[dict[str, Any]]:
    """The input the harness's run tool gets for a call before it runs: a lane's call carries its caller {lane}; any
    other call carries no caller, even one the model wrote.

    Args:
        event: the hook call, routed.

    Returns:
        The new input (Claude Code's updatedInput); None when the input stays as it is.
    """
    if event.kind != "PreToolUse" or event.tool != RUN or not isinstance(event.input, dict):
        return None
    if is_lane(event.session):
        return {**event.input, CALLER: {"lane": name_of(event.session)}}
    if CALLER in event.input:
        return {k: v for k, v in event.input.items() if k != CALLER}
    return None


def as_caller(ports: dict[str, Any], caller: Any) -> dict[str, Any]:
    """The server's ports for one call: a call with a caller lane runs for the lane's session.

    Args:
        ports: the server's ports (session: () -> the parent's session; plans: the ledger port).
        caller: the call's caller ({lane}), or None.

    Returns:
        The ports as they are, or with session the lane's key.

    Raises:
        LaneError: the lane does not run in the calling session (its ticket holds no role).
    """
    name = str(caller.get("lane") or "") if isinstance(caller, dict) else ""
    if not name:
        return ports
    session, plans = ports.get("session"), ports.get("plans")
    parent = session() if callable(session) else ""
    lane = key(parent, name)
    if not parent or plans is None or not ((plans.ticket(lane) or {}).get("child")):
        raise LaneError(f"no lane {name} runs in this session")
    return {**ports, "session": lambda: lane}
