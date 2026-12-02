"""Takeover (plan 226): a new session carries an old session's open plan on, after the user's Approve in the plan's
form. The old session's copy is in the memory (sessions.resume joined it), so its newest ticket holds the plan in force
and its work; each finished step is on origin (utils/plan/stepush.py), and the copy knows it (utils/ledger/pace.py).

found (plan.takeover {sid}) refuses with why:
- the sid is this session's own;
- neither the ledger nor the memory holds the session, or it has no plan in force (closed, or never approved);
- a plan with children or lanes, or a child's card plan (not yet: a later plan);
- this session has a plan in force;
- the plan's folder is no clone here;
- origin's branch of the plan is not at the copy's last commit (its base when no step was done), or cannot be read.
present then keeps the old plan's approved revision under its own desk id, waiting for the form, and the work it
carries in a note (NOTE, key the desk id): the old sid and platform id, the plan's number, base and branch, and the
ticket's work (CARRIED). Only the user's Approve opens it."""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any, Optional

from harness.utils.git.facts import top
from harness.utils.git.run import run_git
from harness.utils.ledger import store
from harness.utils.plan import branching, tickets
from harness.utils.sessions import names, resume, rules
from harness.utils.shapes import ApprovedPlan, PlanItems, PlanStore, Ticket

NOTE = "plan.takeover"  # pl_notes: key the desk id; text the old work (JSON); sid the session that takes it over
RUNTIME = ("type", "id", "plan_id", "rev", "base", "sha", "grants", "commit")  # an ApprovedPlan's keys, not items
CARRIED = ("step", "phase", "commits", "doneSteps", "priorCommits", "skips", "stepCommits", "spentPlan")


class TakeoverError(ValueError):
    """A takeover is refused; the message says why and the move."""


def held(port: PlanStore, sid: str) -> tuple[Optional[Ticket], str, str]:
    """The old session's newest ticket, its platform id and the branch its plan last pushed, from the ledger and the
    memory.

    Args:
        port: the ledger port.
        sid: the old session's id.

    Returns:
        (its ticket, or None when neither holds one; its platform id from its title note, "" when none; the branch of
        its ticket's newest push in pl_git_audit, "" when none: a plan may run on a branch of its own).
    """
    mem = rules.memory(port)

    def look(con: sqlite3.Connection) -> tuple[Optional[Ticket], str, str]:
        """Read all three on the ledger's connection and the memory."""
        cons = [con] + ([mem] if mem else [])
        ticket = resume.ticket_of(cons, sid)
        titles = [r[0] for c in cons for r in c.execute(
            "SELECT key FROM pl_notes WHERE kind = ? AND sid = ? ORDER BY at DESC LIMIT 1", (names.TITLE, sid))]
        pushes = sorted((r for c in cons for r in c.execute(
            "SELECT at, local_ref FROM pl_git_audit WHERE sid = ? AND kind = 'push' AND tickets LIKE ?",
            (sid, f'%"{(ticket or {}).get("id")}"%'))), reverse=True)
        return ticket, (titles[0] if titles else ""), (str(pushes[0][1]) if pushes else "")
    try:
        return port.read(look) or (None, "", "")
    finally:
        if mem:
            mem.close()


def origin_head(repo: str, branch: str) -> str:
    """The commit origin's branch is at; "" when origin has no such branch.

    Raises:
        TakeoverError: origin cannot be read.
    """
    code, out = run_git(repo, ["ls-remote", "origin", f"refs/heads/{branch}"])
    if code != 0:
        raise TakeoverError(f"origin cannot be read here ({out.strip()[-200:]}): fix the clone's origin, then again")
    return out.split()[0] if out.strip() else ""


def found(port: PlanStore, me: str, sid: str) -> dict[str, Any]:
    """The old session's plan and its work, when it can be taken over here.

    Args:
        port: the ledger port.
        me: this session's id.
        sid: the old session's id.

    Returns:
        {ticket, plan, platform, branch, head, repo}.

    Raises:
        TakeoverError: a refusal of the module's list, with why and the move.
    """
    if not sid or sid == me:
        raise TakeoverError("name the old session's id (sid): this session's own plan is already here")
    ticket, platform, pushed = held(port, sid)
    if ticket is None:
        raise TakeoverError(f"session {sid} is in neither the ledger nor the memory: load it first with "
                            "run('sessions', 'resume', {\"name\": \"<its name>\"})")
    plan = tickets.approved_plan(ticket)
    if plan is None:
        raise TakeoverError(f"session {sid} has no plan in force (closed, or never approved): nothing to take over")
    if plan.get("children") or ticket.get("crew") or ticket.get("child"):
        raise TakeoverError(f"plan {tickets.number(ticket)} has children or lanes, or is a child's card: a takeover of "
                            "such a plan is not built yet")
    mine = tickets.in_force(port, me)
    if mine:
        raise TakeoverError(f"this session has plan {tickets.number(mine[0])} in force: deliver or close it first")
    repo = top(plan.get("root") or "")
    if not repo:
        raise TakeoverError(f"the plan's folder {plan.get('root')} is no clone here: clone its repository there first")
    branch = pushed or branching.name(ticket)
    head = origin_head(repo, branch)
    last = (ticket.get("commits") or [""])[-1]
    if not (head == last if last else head in ("", plan.get("base"))):
        raise TakeoverError(f"origin's {branch} is at {head[:12] or 'nothing'}, but the copy knows "
                            f"{(last or plan.get('base') or '?')[:12]}: load the old session's newer copy (sessions."
                            "resume), or push its steps from there")
    return {"ticket": ticket, "plan": plan, "platform": platform, "branch": branch, "head": head, "repo": repo}


def present(port: PlanStore, me: str, sid: str, got: dict[str, Any]) -> tuple[str, int, PlanItems, list[str]]:
    """Present the old plan here, under its own desk id, and keep its work in a note.

    Args:
        port: the ledger port.
        me: this session's id.
        sid: the old session's id.
        got: what found gave.

    Returns:
        (the desk id, the revision, its items, the lines that say what Approve does).
    """
    ticket, plan = got["ticket"], got["plan"]
    items = items_of(plan)
    draft = str(ticket.get("draft") or plan.get("plan_id"))
    plan_id, rev, _ = port.present(items, plan_id=draft, sid=me, why={"takeover": f"from session {sid}"})
    work = {"sid": sid, "platform": got["platform"], "number": tickets.number(ticket), "base": plan.get("base"),
            "branch": got["branch"], "head": got["head"], "ticket": {k: ticket[k] for k in CARRIED if k in ticket}}
    port.write(lambda con, rec: store.note(con, NOTE, "plan", plan_id, json.dumps(work), me, int(time.time() * 1000)))
    steps = len(tickets.steps_of(plan))
    done = steps if ticket.get("phase") == tickets.DELIVER else int(ticket.get("step") or 0)  # step: the open one
    return plan_id, rev, items, [
        f"Takeover of plan {work['number']} from session {sid}: {done} of {steps} steps done, its branch "
        f"{got['branch']} on origin at {got['head'][:12] or 'nothing yet'}.",
        "The user's Approve moves it here (its number, branch and finished steps) and archives that session."]


def kept(port: PlanStore, me: str, plan_id: str) -> Optional[dict[str, Any]]:
    """The work a takeover of this desk plan keeps for this session; None when it is no takeover.

    Args:
        port: the ledger port.
        me: this session's id.
        plan_id: the desk id.

    Returns:
        The note's work, newest first; None for none.
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND key = ? AND sid = ? ORDER BY at DESC, rowid DESC "
                     "LIMIT 1", (NOTE, plan_id, me))
    return json.loads(rows[0]["text"]) if rows else None


def items_of(plan: ApprovedPlan) -> PlanItems:
    """A plan's items without the keys an approval added (RUNTIME)."""
    return {k: v for k, v in plan.items() if k not in RUNTIME}
