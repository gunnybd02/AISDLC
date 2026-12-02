"""Takeover (plan 226): a new session carries an old session's open plan on, after the user's Approve in the plan's
form. The old session's copy is in the memory (sessions.resume joined it), so its newest ticket holds the plan in force
and its work; each finished step is on origin (utils/plan/stepush.py), and the copy knows it (utils/ledger/pace.py).

found (plan.takeover {sid}) refuses with why:
- the sid is this session's own;
- neither the ledger nor the memory holds the session, or it has no plan in force (closed, or never approved);
- a plan with children or lanes, or a child's card plan (not yet: a later plan);
- this session has a plan in force;
- the plan's folder is no clone here;
- origin's branch of the plan (the branch its newest push named, else plan/p<N>-<hex>) is not at the copy's last
  commit (its base when no step was done), or cannot be read.
present then keeps the old plan's approved revision under its own desk id, waiting for the form, and the work it
carries in a note (NOTE, key the desk id): the old sid and platform id, the plan's number, base and branch, and the
ticket's work (CARRIED). Only the user's Approve opens it: then taken (utils/plan/approval.py) puts the clone on the
old branch, gives the ticket the old number, base and work, and answers the old session's archive call."""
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


def switch(repo: str, work: dict[str, Any]) -> str:
    """Put the clone on the old plan's branch: at origin's head when a step was pushed, else made at the plan's base.

    Args:
        repo: the repository's root.
        work: the takeover's work (kept).

    Returns:
        "" when the clone is there; else why not, for the model.
    """
    branch, at, base = work["branch"], work.get("head") or "", work.get("base") or ""
    have = run_git(repo, ["rev-parse", "--verify", "-q", f"refs/heads/{branch}"])[0] == 0
    moves = [["fetch", "-q", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"] if at
             else ["fetch", "-q", "origin"],
             ["switch", "-q", branch] if have else ["switch", "-q", "-c", branch, f"origin/{branch}" if at else base]]
    if have and at:
        moves.append(["merge", "-q", "--ff-only", f"origin/{branch}"])
    for words in moves:
        code, out = run_git(repo, words)
        if code != 0:
            return f"{' '.join(words[:2])} failed ({out.strip()[-200:]})"
    now = head_of(repo)
    return "" if now == (at or base) else f"the clone is at {(now or '?')[:12]}, not at {(at or base)[:12]}"


def head_of(repo: str) -> str:
    """The commit the clone stands on; "" for none."""
    code, out = run_git(repo, ["rev-parse", "-q", "--verify", "HEAD"])
    return out.strip() if code == 0 else ""


def archive_line(platform: str) -> str:
    """What the model does with the old session once the plan is here: its archive call, or the user archives it."""
    if not platform:
        return ("The old session's platform id is not in its copy: ask the user to archive it in the app, so two "
                "sessions never work one plan.")
    return ("The user's Approve also archives the old session, so two sessions never work one plan: make this call "
            f"now: mcp__claude-code-remote__archive_session {json.dumps({'session_id': platform})}")


def taken(port: PlanStore, me: str) -> list[str]:
    """After the form's Approve: when the plan now in force is a takeover's, its old work moves here. The clone goes
    on the old branch (switch), and the ticket keeps the old number (rootId), base and work (CARRIED), so the branch,
    the store folder and step_done's head check all match the old session's.

    Args:
        port: the ledger port.
        me: this session's id.

    Returns:
        The notes for the model: where the plan goes on and the old session's archive call; [] when the plan in force
        is no takeover (branching.made then makes its branch).
    """
    ticket = port.ticket(me)
    plan = tickets.approved_plan(ticket)
    work = kept(port, me, str(plan.get("plan_id"))) if plan else None
    if not work or (ticket or {}).get("tookFrom"):
        return []
    repo = top(plan.get("root") or "") or ""
    why = switch(repo, work) if repo else "the plan's folder is no clone here"

    def change(con: sqlite3.Connection, rec: object) -> None:
        """The ticket carries the old work, in the approval's own ticket."""
        fresh = tickets.latest(con, me)
        tickets.save(con, {**fresh, **work["ticket"], "rootId": work["number"],
                           "plan": {**fresh["plan"], "base": work.get("base")},
                           "tookFrom": {"sid": work["sid"], "platform": work.get("platform") or ""}})
    port.write(change)
    after = port.ticket(me) or {}
    steps = len(tickets.steps_of(after.get("plan") or {}))
    where = ("every step is done: push, the pull request, then plan.merge" if after.get("phase") == tickets.DELIVER
             else f"step {int(after.get('step') or 0) + 1} of {steps} is open")
    line = (f"Plan {work['number']} is taken over from session {work['sid']}: the clone is on {work['branch']} at "
            f"{head_of(repo)[:12] or '?'}; {where}." if not why else
            f"Plan {work['number']} is taken over from session {work['sid']}, but its branch {work['branch']} is not "
            f"in place: {why}. Put the clone on it at {(work.get('head') or work.get('base') or '?')[:12]} before "
            "step_done.")
    return [line, archive_line(str(work.get("platform") or ""))]
