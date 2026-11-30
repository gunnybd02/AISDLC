"""Branching (plan 192): the branch of a plan, made by the harness. A plan the form approves in a clone on a protected
branch (main) or on a detached HEAD, as a fresh cloud session's clone starts, gets plan/p<N>-<the desk id's last 6 hex>
at its HEAD; the changes not committed yet stay. A parent's plan (with children) keeps the control branch flow of the
orchestra, a plan on a branch of its own stays on it, and a new repository with no commit makes its root commit on main. step_done and push name the same branch when they refuse a
detached HEAD: before plan 192 nothing made it, and the push refusal named no next step."""
from __future__ import annotations

from harness.utils.git.branches import current
from harness.utils.git.facts import top
from harness.utils.git.run import GitError, git
from harness.utils.plan import tickets
from harness.utils.shapes import PlanStore, Ticket


def name(ticket: Ticket) -> str:
    """The plan's branch: plan/p<its number>-<the last 6 hex of its desk id>, unique across sessions.

    Args:
        ticket: the session's ticket.

    Returns:
        The branch name.
    """
    return f"plan/p{tickets.number(ticket)}-{str(ticket.get('draft') or '')[-6:]}"


def made(port: PlanStore, sid: str) -> list[str]:
    """After a form approval: make the plan's branch when its clone is on a protected branch or a detached HEAD.

    Args:
        port: the ledger port (the ticket, and which branches are protected).
        sid: the session whose plan was approved.

    Returns:
        One note for the model: the branch made, or why it was not and the move to make; [] when nothing was to do.
    """
    found = tickets.in_force(port, sid)
    if found is None:
        return []
    ticket, plan = found
    repo = top(plan.get("root") or "") if not plan.get("children") else ""
    if not repo:
        return []
    on = current(repo)
    if on and not port.protected(on, repo):
        return []  # a branch of its own already
    try:
        head = git(repo, "rev-parse", "--verify", "-q", "HEAD").strip()
    except GitError:
        return []  # a new repository: its root commit is made on main (steps.py, s1.first-commit)
    branch = name(ticket)
    try:
        git(repo, "switch", "-q", "-c", branch)
    except GitError as e:
        return [f"The plan's branch {branch} was not made ({str(e).strip()[-200:]}): make it, or switch to it, before "
                f"step_done: git switch -c {branch}"]
    return [f"The harness made the plan's branch {branch} at {head[:12]} (the clone was on "
            f"{on or 'a detached HEAD'}): step_done commits there, and git.push pushes it."]


def refusal(on: str, ticket: Ticket) -> str:
    """Why a step or a push is refused on a protected branch or a detached HEAD, and the move: the plan's branch.

    Args:
        on: the branch the clone is on ("" for a detached HEAD).
        ticket: the session's ticket.

    Returns:
        The words after the refusal's code.
    """
    where = f"{on} is protected" if on else "a detached HEAD is not a branch of the plan"
    return f"{where}; make the plan's branch: git switch -c {name(ticket)}, then run it again"
