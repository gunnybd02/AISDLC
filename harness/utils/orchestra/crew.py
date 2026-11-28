"""Crew: the single writer of the children's state (docs/05-orchestra.md sections 6 and 7). The parent's delegated
ticket holds the grant and the crew (one CrewEntry per started child); every change of a child's state is also one
row of the story, pl_children, which is never changed in place.

- open_delegated: the user approved a plan with children; its ticket takes the grant, keeps the crew of an earlier
  revision, and a "pending" story row is written for each child not yet in the crew.
- room: whether the parent may start a child now (delegated plan in force, a child of it, not started, under the cap).
- start: the child's cloud session exists; its entry is written as running. A child sent back or answered (its
  entry holds fresh: the note on its branch) is started again in a fresh session, its rounds kept.

In the cloud harness code cannot open a session (only the model's create_session can), so a child counts as running
only once its session id comes back: the hook reads it from the answer of the create_session that spawn's kept call
filled (autostart), or orchestra started gives it; a failed create_session leaves no ghost."""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from typing import Optional

from harness.utils.contracts import Event, now
from harness.utils.forge import fill, sessions
from harness.utils.orchestra import autopilot
from harness.utils.orchestra import card as cards
from harness.utils.plan import tickets
from harness.utils.sessions import cloud
from harness.utils.shapes import ApprovedPlan, Card, CrewEntry, PlanStore, Ticket

PENDING, RUNNING, HANDED_BACK = "pending", "running", "handed back"
ACCEPTED, FORGOTTEN, RELEASED, REMOVED = "accepted", "forgotten", "released", "removed"
ENDED = (ACCEPTED, FORGOTTEN, RELEASED, REMOVED)
BUSY = (RUNNING, "reserved")
ASKED = "asked"  # a story row only: the child asked a question (its handback's row is HANDED_BACK)


def delegated(ticket: Optional[Ticket]) -> Optional[ApprovedPlan]:
    """The delegated plan in force under a ticket: open, with a plan that has children.

    Args:
        ticket: a ticket, or None.

    Returns:
        The ApprovedPlan, its id the number its runs are named after (tickets.number, kept across revisions), or None
        when the ticket holds no delegated plan in force.
    """
    plan = tickets.approved_plan(ticket)
    return {**plan, "id": tickets.number(ticket)} if plan and plan.get("children") else None


def story(con: sqlite3.Connection, plan: int, child: Card, state: str, rounds: int = 0, sid: str = "",
          model: str = "", at: Optional[int] = None) -> None:
    """Append one row of a child's story to pl_children. The story is append-only, and no child's state is read from
    it (the crew in the ticket holds that): it tells when each thing happened (costrange reads its work from it).

    Args:
        con: the connection of the transaction.
        plan: the parent plan's number.
        child: the child's card (name, unit, goal, ac).
        state: the state it enters, or what the child did (HANDED_BACK, ASKED: rows the doorbell adds).
        rounds: how many times it was sent back.
        sid: its session id, once known.
        model: the model it was started with.
        at: when it happened, ms; now when None (a comment heard late keeps the time GitHub gives it).
    """
    con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, plan, child["name"], child.get("unit", ""), state, rounds, sid, model,
                 child.get("goal", ""), json.dumps(child.get("ac", []), ensure_ascii=False),
                 now() if at is None else int(at)))


def open_delegated(con: sqlite3.Connection, sid: str) -> Optional[Ticket]:
    """Make the session's ticket a delegated one, after its plan with children opened (utils/plan/opening.py): the
    grant of the plan, the crew it already had (a revision keeps its children), and a pending story row for each child
    neither in the crew nor in the story of this plan number.

    Args:
        con: the connection of the transaction.
        sid: the parent's session.

    Returns:
        The ticket saved; None when the plan in force has no children.
    """
    ticket = tickets.latest(con, sid)
    plan = delegated(ticket)
    if plan is None:
        return None
    crew = dict(ticket.get("crew") or {})
    told = {name for (name,) in con.execute("SELECT name FROM pl_children WHERE plan_id = ?", (plan["id"],))}
    for child in plan["children"]:
        if child["name"] not in crew and child["name"] not in told:
            story(con, plan["id"], child, PENDING)
    return tickets.save(con, {**ticket, "grant": cards.grant(plan), "crew": crew})


def blocks_other(ticket: Optional[Ticket], plan_id: Optional[str] = None) -> str:
    """Why the session may not present or approve another plan: a delegated plan runs in it (section 5.4), and
    approving another plan would close it and orphan its children. A revision of that plan (plan_id its draft) is
    allowed.

    Args:
        ticket: the session's ticket.
        plan_id: the desk id of the plan to approve; None when a new plan is presented.

    Returns:
        The reason, or "" when nothing blocks.
    """
    plan = delegated(ticket)
    if plan is None or (plan_id is not None and plan_id == ticket.get("draft")):
        return ""
    return (f"the delegated plan {ticket.get('draft')} (plan {plan['id']}) runs in this session: finish it first "
            "(the children hand back, then it closes) or revise it with plan_revise")


def store_tag(ticket: Optional[Ticket]) -> str:
    """The plan marker of a session's copies in the store: "orch.<plan id>.<child name>" for a child,
    "orch.<plan id>.parent" for the parent of a delegated plan (open or closed), "" otherwise.

    Args:
        ticket: the session's newest ticket.

    Returns:
        The marker, or "".
    """
    role = (ticket or {}).get("child")
    if isinstance(role, dict) and role.get("draft") and role.get("name"):
        return f"orch.{role['draft']}.{role['name']}"
    plan = (ticket or {}).get("plan") or {}
    return f"orch.{ticket['draft']}.parent" if plan.get("children") and ticket.get("draft") else ""


def running(ticket: Ticket) -> list[str]:
    """The children of the crew that run now (running or reserved).

    Args:
        ticket: the parent's delegated ticket.

    Returns:
        Their names, in the crew's order.
    """
    return [name for name, entry in (ticket.get("crew") or {}).items() if entry.get("state") in BUSY]


def room(ticket: Optional[Ticket], name: str, cap: int) -> Card:
    """The card of a child the parent may start now: a delegated plan the user approved is in force, the name is one of
    its children, the child has not started (or was forgotten) and fewer than cap children run, or the child waits for
    a fresh session (sent back or answered through a note on its branch).

    Args:
        ticket: the parent's ticket.
        name: the child's name.
        cap: the children that may run at once (the config's limits.children).

    Returns:
        The child's Card.

    Raises:
        ValueError: the reason it may not start, for the model.
    """
    plan = delegated(ticket)
    if plan is None:
        raise ValueError("no delegated plan is in force in this session: present a plan with children and ask the "
                         "user with the form first")
    card = cards.card_of(plan, name)
    if card is None:
        raise ValueError(f"{name} is no child of plan {plan['id']}: its children are "
                         + ", ".join(c["name"] for c in plan["children"]))
    entry = (ticket.get("crew") or {}).get(name)
    if entry and entry.get("fresh"):
        return card  # sent back or answered: it runs already and waits for its fresh session
    if entry and entry.get("state") != FORGOTTEN:
        raise ValueError(f"{name} has started already (state {entry.get('state')}, session {entry.get('sid')})")
    busy = running(ticket)
    if len(busy) >= cap:
        raise ValueError(f"{cap} children run already ({', '.join(busy)}): accept or forget one before you spawn "
                         "another")
    return card


def start(con: sqlite3.Connection, sid: str, name: str, child_sid: str, cap: int, model: str = "") -> CrewEntry:
    """Record a started child: its crew entry as running with its cloud session, and a running story row. Every check
    of room is made again inside the transaction, and the session may be the child of no other crew entry.

    Args:
        con: the connection of the transaction.
        sid: the parent's session.
        name: the child's name.
        child_sid: the child's cloud session id.
        cap: the children that may run at once (the config's limits.children).
        model: the model it was started with, if one was named.

    Returns:
        The CrewEntry written.

    Raises:
        ValueError: the reason it may not be recorded.
    """
    ticket = tickets.latest(con, sid)
    card = room(ticket, name, cap)
    if child_sid == sid:
        raise ValueError("that is this session: give the new child's session id")
    taken = [n for n, e in (ticket.get("crew") or {}).items() if e.get("sid") == child_sid and e.get("state") not in ENDED]
    if taken:
        raise ValueError(f"session {child_sid} is the child {taken[0]} already: one session is one child")
    old = (ticket.get("crew") or {}).get(name) or {}
    if old.get("fresh"):  # the same child in a fresh session: its rounds and history stay
        again: CrewEntry = {**old, "card": dict(card), "sid": child_sid, "state": RUNNING, "at": now(), "model": model or old.get("model", ""),
                            "sessions": list(old.get("sessions", [])) + [old.get("sid")]}
        again.pop("fresh", None)
        story(con, delegated(ticket)["id"], card, RUNNING, again.get("backs", 0), sid=child_sid, model=again["model"])
        tickets.save(con, {**ticket, "crew": {**(ticket.get("crew") or {}), name: again}})
        return again
    entry: CrewEntry = {"unit": card["unit"], "card": dict(card), "sid": child_sid, "state": RUNNING, "backs": 0, "checkedAt": None,
                        "adopted": False, "model": model, "reportSid": sid, "at": now(), "sentBackAt": None, "sent": []}
    plan = delegated(ticket)
    story(con, plan["id"], card, RUNNING, sid=child_sid, model=model)
    tickets.save(con, {**ticket, "crew": {**(ticket.get("crew") or {}), name: entry}})
    return entry


def status(ticket: Optional[Ticket], cap: int) -> str:
    """The state of a delegated plan: "Plan N: x of y accepted", then one line per child (name | unit | state |
    session | rounds); a child not yet started is pending.

    Args:
        ticket: the parent's ticket.
        cap: the children that may run at once (the config's limits.children).

    Returns:
        The text; a sentence when no delegated plan is in force.
    """
    plan = delegated(ticket)
    if plan is None:
        return "No delegated plan is in force in this session."
    crew = ticket.get("crew") or {}
    done = sum(1 for e in crew.values() if e.get("state") == ACCEPTED)
    lines = [f"Plan {plan['id']}: {done} of {len(plan['children'])} accepted; {len(running(ticket))} of {cap} may run."]
    for child in plan["children"]:
        entry = crew.get(child["name"], {})
        rounds = f", sent back {entry['backs']}x" if entry.get("backs") else ""
        fresh = f" | waits for a fresh session: {entry['fresh']['note']}" if entry.get("fresh") else ""
        lines.append(f"- {child['name']} | {child.get('unit')} | {entry.get('state', PENDING)}{rounds} | "
                     f"session {entry.get('sid') or '-'}{fresh}")
    return "\n".join(lines)


CHECKIN = (" This is the first child: set a check-in now, since no child messages you: "
           f"{cloud.SERVER}send_later with delay_minutes 30 and message \"Orchestra check-in: run `"
           f"{autopilot.SHELL_CALL}` (it reads each child's draft: a handback or a question comment; a handback it "
           "checks, then merges or sends back), and set the next check-in while a child still runs.\".")


def checkin(ticket: Optional[Ticket]) -> str:
    """The words that ask the parent to set its first check-in: only when no child has started before.

    Args:
        ticket: the parent's ticket, read before the child was recorded.

    Returns:
        The words; "" when a child started already.
    """
    return "" if (ticket or {}).get("crew") else CHECKIN


SESSION = re.compile(r"session_[0-9A-Za-z]{8,}")


def spawned(port: PlanStore, event: Event, plan: ApprovedPlan) -> str:
    """The child a create_session call opened, when the call was filled from a call spawn kept for this session.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call (its input is the kept call).
        plan: the delegated plan in force.

    Returns:
        The child's name; "" when the call is no kept call of spawn (a call typed by hand records no child).
    """
    text = json.dumps(event.input, ensure_ascii=False, sort_keys=True)
    rows = port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND target = ? AND sid = ? AND text = ?",
                     (fill.KEPT, "create_session", event.session, text))
    title = str((event.input or {}).get("title") or "")
    return next((c["name"] for c in plan["children"] if rows and title == f"Orchestra p{plan['id']}: {c['name']}"), "")


def autostart(port: PlanStore, event: Event, cap_of: int = 0) -> list[str]:
    """After a create_session that spawn's kept call filled and that answered a session id: record the child as
    running from that answer, so the parent never types the id. A call not filled from spawn's kept call, or with no
    session id in its answer, records nothing; a child recorded with that session already is left as it is.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of any tool.
        cap_of: the children that may run at once; 0 for the number of the plan's children (spawn kept the cap).

    Returns:
        The note for the parent: the child runs, and the first check-in when it is the first child (the parent
        watches only its control pull request, never a child's draft); [] when nothing was recorded.
    """
    if event.kind != "PostToolUse" or not sessions.is_call(event.tool) or not event.session:
        return []
    text = event.response if isinstance(event.response, str) else json.dumps(event.response)
    found = SESSION.search(text or "")
    ticket = port.ticket(event.session)
    plan = delegated(ticket)
    name = spawned(port, event, plan) if found and plan else ""
    if not name:
        return []
    child_sid = found.group(0)
    held = (ticket.get("crew") or {}).get(name) or {}
    if held.get("sid") == child_sid and held.get("state") not in ENDED:
        return []
    model = sessions.model_id(cards.card_of(plan, name).get("model"))
    cap = cap_of or len(plan["children"])
    try:
        entry = port.write(lambda con, rec: start(con, event.session, name, child_sid, cap, model))
    except ValueError as e:
        return [f"The harness could not record {name} from the create_session answer: {e}"]
    return [f"The harness recorded child {name} as running in session {entry['sid']}: no started call is needed."
            f"{checkin(ticket)}"]
