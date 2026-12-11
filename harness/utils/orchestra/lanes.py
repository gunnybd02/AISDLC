"""Lanes: the cards of a plan in mode orchestra own run as subagents of the parent session, one lane each
(.claude/docs/subagent-lanes-design.md). A lane is a session of its own in the ledger: its key is <parent>~<name> and
its ticket holds its child role and its card plan, so the plan code (the gate, verify, step_done, push, handback) works
per lane as it works per child session.

- key, is_lane, parent_of, name_of: the lane's key and its parts;
- bind, bound, agent_of: the subagent of a lane, kept as one note lane.agent (target the agent id, key the parent's
  session, text the lane's key), written once;
- opened, later: a lane's ticket opened for a plan is kept as a note lane.open; a binding or launch before the latest
  opening no longer counts, so a later plan in the session may run a card of the same name as a lane again;
- routed: the hook judges and records a call of a subagent bound to a lane as the lane's session;
- stamp, as_caller: the MCP server is not told who calls, so the hook stamps a lane's caller into its call of the
  harness's run tool (updatedInput), and the server runs it for the lane's session; a caller the model wrote into
  any other call is taken off;
- launched, taken: the hook keeps the Agent call that starts a lane (note lane.launch, key its tool_use_id), and binds
  the subagent at its first take of that lane;
- folder_of: a lane's own clone. Its start, orders and end are utils/orchestra/lanelife.py."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import replace
from typing import Any, Optional

from harness.utils import scripts
from harness.utils.contracts import Event
from harness.utils.ledger.store import note
from harness.utils.orchestra import lanebrief
from harness.utils.shapes import PlanStore

SEP = "~"  # never in a Claude Code session id
AGENT, LAUNCH, OPEN = "lane.agent", "lane.launch", "lane.open"
RUN = "mcp__harness__run"
CODE = "mcp__harness__code"  # the code tool also takes a caller: a script's calls run for the lane that sent it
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
    rows = port.rows(f"SELECT n.text FROM pl_notes n WHERE n.kind = '{AGENT}' AND n.target = ? AND n.key = ? AND "
                     f"{later('n.text')} ORDER BY n.rowid LIMIT 1", (agent, parent))
    return rows[0]["text"] if rows else ""


def agent_of(port: PlanStore, lane: str) -> str:
    """The subagent bound to a lane.

    Args:
        port: the ledger port.
        lane: the lane's key.

    Returns:
        Its agent_id; "" before its take since the lane's latest opening.
    """
    rows = port.rows(f"SELECT n.target FROM pl_notes n WHERE n.kind = '{AGENT}' AND n.text = ? AND {later('n.text')} "
                     "ORDER BY n.rowid LIMIT 1", (lane,))
    return rows[0]["target"] if rows else ""


def later(lane: str) -> str:
    """The SQL condition that a pl_notes row (alias n) came after the latest opening of a lane.

    Args:
        lane: the SQL of the lane's key in that row (n.text for a binding, n.target for a launch).

    Returns:
        The condition; true for every row of a lane never opened by note.
    """
    return (f"n.rowid > (SELECT COALESCE(MAX(o.rowid), 0) FROM pl_notes o WHERE o.kind = '{OPEN}' AND "
            f"o.target = {lane})")


def opened(con: sqlite3.Connection, parent: str, lane: str, draft: str, at: int) -> None:
    """Keep that a lane's ticket was opened for a plan (note lane.open): bindings and launches before it stop counting.

    Args:
        con: the connection of the transaction.
        parent: the parent's session id.
        lane: the lane's key.
        draft: the desk id of the plan it opens for.
        at: the time in ms.
    """
    note(con, OPEN, lane, draft, draft, parent, at)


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
    held = con.execute(f"SELECT n.target FROM pl_notes n WHERE n.kind = '{AGENT}' AND n.text = ? AND {later('n.text')} "
                       "LIMIT 1", (lane,)).fetchone()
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
    lane = bound(port, event.session, event.agent) or taken(port, event)
    return replace(event, session=lane) if lane else event


def take_of(event: Event) -> str:
    """The lane a call takes, by a literal name: orchestra.take of a run call, or a take of an orchestra group in a code
    call (read from the script, which is not run).

    Args:
        event: the hook call.

    Returns:
        The lane's name; "" for any other call, a take whose name is computed or positional, or a take of another block.
    """
    given = event.input if isinstance(event.input, dict) else {}
    if event.kind != "PreToolUse":
        return ""
    if event.tool == RUN:
        args = given.get("args") if isinstance(given.get("args"), dict) else {}
        return str(args.get("lane") or "") if (given.get("block"), given.get("action")) == ("orchestra", "take") else ""
    if event.tool == CODE:
        for call in scripts.calls_of(str(given.get("code") or "")).calls:
            if call.group.startswith("orchestra_") and call.name == "take" and not call.computed:
                return str(call.args.get("lane") or "")
    return ""


def taken(port: PlanStore, event: Event) -> str:
    """At a subagent's first take of a lane (orchestra.take with args.lane, in a run call or in a script), before it runs:
    bind the agent to that lane when the parent opened and launched it and no agent has it yet.

    Args:
        port: the ledger port.
        event: the hook call of an unbound subagent.

    Returns:
        The lane's key when the agent is bound now; "" for any other call, or a lane it may not take.
    """
    name = take_of(event)
    if not name:
        return ""
    lane = key(event.session, name)
    if not ((port.ticket(lane) or {}).get("child")) or not is_launched(port, lane) or agent_of(port, lane):
        return ""
    try:
        return port.write(lambda con, rec: bind(con, event.session, name, event.agent, int(time.time() * 1000)))
    except LaneError:
        return ""


def stamp(event: Event) -> Optional[dict[str, Any]]:
    """The input the harness's run or code tool gets for a call before it runs: a lane's call carries its caller {lane};
    any other call carries no caller, even one the model wrote.

    Args:
        event: the hook call, routed.

    Returns:
        The new input (Claude Code's updatedInput); None when the input stays as it is.
    """
    if event.kind != "PreToolUse" or event.tool not in (RUN, CODE) or not isinstance(event.input, dict):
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


def folder_of(port: PlanStore, sid: str) -> str:
    """A lane's folder, from its ticket.

    Args:
        port: the ledger port.
        sid: a lane's key (any other session has none).

    Returns:
        The folder; "" for a session that is no lane.
    """
    if not is_lane(sid):
        return ""
    return str((((port.ticket(sid) or {}).get("child") or {}).get("lane") or {}).get("folder") or "")


def launched(port: PlanStore, event: Event) -> list[str]:
    """At the parent's Agent call of a lane's brief, before it runs: keep the call (note lane.launch, key its
    tool_use_id), so only a launched lane is taken.

    Args:
        port: the ledger port.
        event: the hook call.

    Returns:
        One note for the model; [] for any other call or a lane this session did not open.
    """
    given = event.input if isinstance(event.input, dict) else {}
    found = lanebrief.parse(given.get("prompt")) if event.kind == "PreToolUse" and event.tool == "Agent" else None
    if not found or is_lane(event.session) or event.agent:
        return []
    lane = key(event.session, found["name"])
    if not ((port.ticket(lane) or {}).get("child")):
        return []
    port.write(lambda con, rec: note(con, LAUNCH, lane, event.call or "", found["name"], event.session,
                                     int(time.time() * 1000)))
    return [f"Lane {found['name']} of plan {found['plan']} starts now; its report comes back to you when it ends."]


def is_launched(port: PlanStore, lane: str) -> bool:
    """Whether the parent's Agent call of a lane was seen.

    Args:
        port: the ledger port.
        lane: the lane's key.

    Returns:
        True after launched kept it.
    """
    return bool(port.rows(f"SELECT 1 AS x FROM pl_notes n WHERE n.kind = '{LAUNCH}' AND n.target = ? AND "
                          f"{later('n.target')} LIMIT 1", (lane,)))

