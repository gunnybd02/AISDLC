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
  any other call is taken off;
- folder_for, make_folder, role, open_lane: orchestra.lane makes the lane's own clone, its ticket (the child role,
  with the lane's folder) and its crew entry, running from then on and counted against the plan's lanes at once;
- launched: the hook keeps the Agent call that starts a lane (note lane.launch, key its tool_use_id)."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Optional

from harness.utils.contracts import Event
from harness.utils.git.facts import top
from harness.utils.git.run import git
from harness.utils.ledger.store import note
from harness.utils.orchestra import crew, lanebrief
from harness.utils.orchestra.brief import branch
from harness.utils.orchestra.card import HOME_SPEC, behaviour_id
from harness.utils.plan import tickets
from harness.utils.shapes import Card, ChildRole, PlanStore

SEP = "~"  # never in a Claude Code session id
AGENT, LAUNCH = "lane.agent", "lane.launch"
RUN = "mcp__harness__run"
CALLER = "caller"
FOLDER = "lanes"  # beside the clones of the session: <work>/lanes/p<plan>-<name>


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


def folder_for(work: str, plan: int, name: str) -> Path:
    """The lane's own folder: <work>/lanes/p<plan>-<name>, where work is the session's working folder, or the folder
    beside the clone it stands in, so a lane's clone is never inside another clone.

    Args:
        work: the session's working folder.
        plan: the parent plan's number.
        name: the lane's name.

    Returns:
        The folder (it may not exist yet).
    """
    inside = top(work)
    base = Path(inside).parent if inside else Path(work)
    return base / FOLDER / f"p{plan}-{name}"


def make_folder(clone: str, folder: Path) -> str:
    """Make the lane's own clone: a local clone of the unit's clone, its origin set to that clone's own origin (in the
    cloud, the session's proxy that holds its login), so the lane's branch and pushes go where the clone's go; a folder
    that is a clone already is kept.

    Args:
        clone: the unit's clone in this session.
        folder: the lane's folder.

    Returns:
        "made" or "kept".

    Raises:
        GitError: git cannot read the clone's origin, clone, or set the origin.
    """
    if (folder / ".git").exists():
        return "kept"
    origin = str(git(clone, "remote", "get-url", "origin")).strip()
    folder.parent.mkdir(parents=True, exist_ok=True)
    git(str(folder.parent), "clone", "-q", "--local", clone, str(folder), timeout=600)
    git(str(folder), "remote", "set-url", "origin", origin)
    return "made"


def role(plan: int, draft: str, card: Card, parent: str, unit: dict[str, Any], pr: dict[str, Any],
         folder: str) -> ChildRole:
    """The child role a lane's ticket holds, as a child's brief would give it, with the lane's folder.

    Args:
        plan: the parent plan's number.
        draft: the parent plan's desk id.
        card: the lane's card.
        parent: the parent's session id.
        unit: the unit's spec (card.unit_spec).
        pr: the lane's draft pull request {repo, number, url}, {} for none.
        folder: the lane's own clone.

    Returns:
        The ChildRole: record holds the draft, watched (a lane needs no watch: its report comes back to the parent).
    """
    name = card["name"]
    spec = {**HOME_SPEC, **{k: v for k, v in unit.items() if k in HOME_SPEC}}
    return {"name": name, "plan": plan, "draft": draft, "parent": parent, "branch": branch(plan, name),
            "card": dict(card), "unit": spec, "start": "", "record": {**({"pr": dict(pr)} if pr else {}), "watched": True},
            "behaviours": [behaviour_id(plan, name, n) for n in range(1, len(card.get("ac", [])) + 1)],
            "lane": {"folder": folder}}


def open_lane(con: sqlite3.Connection, parent: str, lane_role: ChildRole, cap: int, model: str) -> str:
    """Start a lane: its crew entry running in the parent's ticket (counted against the lanes at once), and its own
    ticket holding its role. A lane that runs already keeps both.

    Args:
        con: the connection of the transaction.
        parent: the parent's session id.
        lane_role: the lane's role (role).
        cap: the lanes that may run at once.
        model: the model id of its card.

    Returns:
        The lane's key.

    Raises:
        ValueError: the reason it may not start (crew.room: not a card, started, too many running).
    """
    name, lane = lane_role["name"], key(parent, lane_role["name"])
    entry = (tickets.latest(con, parent) or {}).get("crew", {}).get(name) or {}
    if entry.get("sid") != lane or entry.get("state") in crew.ENDED:
        crew.start(con, parent, name, lane, cap, model)
        fresh = tickets.latest(con, parent)
        team = dict(fresh.get("crew") or {})
        team[name] = {**team[name], "lane": dict(lane_role["lane"])}
        tickets.save(con, {**fresh, "crew": team})
    held = tickets.latest(con, lane)
    if not (held and held.get("child")):
        tickets.save(con, {**tickets.blank(lane), "child": lane_role})
    return lane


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
    return bool(port.rows(f"SELECT 1 AS x FROM pl_notes WHERE kind = '{LAUNCH}' AND target = ? LIMIT 1", (lane,)))
