"""Stepush (plan 226): after step_done's commit the plan's branch goes to origin at once, so each finished step is on
GitHub, and a new session can take the plan over (utils/plan/takeover.py) with nothing lost when this machine goes.
It is judged like a push typed in the shell (judge) and kept in pl_git_audit as git.push keeps one. No push:
- with no judge (a test of the steps alone);
- for a child's or a lane's card plan, whose own flow pushes (orchestra push), and for a parent's plan with children
  (the control branch flow);
- with no origin remote, or on a protected branch or a detached HEAD.
A refused or failed push is said, and the step stays done: the next step's push, or git.push in Deliver, carries it."""
from __future__ import annotations

from typing import Optional

from harness.utils.contracts import asked, refused
from harness.utils.git.branches import current
from harness.utils.git.facts import head
from harness.utils.git.run import GitError, git, run_git
from harness.utils.plan.ship import audit
from harness.utils.shapes import ApprovedPlan, GitJudge, PlanStore, Ticket

NOT_PUSHED = "Not pushed to origin ({why}): the step stays done; the next step's push carries it."


def branch_of(port: PlanStore, ticket: Ticket, plan: ApprovedPlan, repo: str) -> str:
    """The branch a step of this plan pushes; "" when the step is not pushed (see the module's list).

    Args:
        port: the ledger port (which branches are protected).
        ticket: the session's ticket after the commit.
        plan: the plan in force.
        repo: the repository's root.

    Returns:
        The branch the clone is on, or "" for a child's, a lane's or a parent's plan, no origin remote, a protected
        branch or a detached HEAD.
    """
    if ticket.get("child") or plan.get("children"):
        return ""
    try:
        remotes = str(git(repo, "remote")).split()
    except GitError:
        return ""
    on = current(repo)
    return on if "origin" in remotes and on and not port.protected(on, repo) else ""


def push(port: PlanStore, sid: str, ticket: Ticket, plan: ApprovedPlan, repo: str,
         judge: Optional[GitJudge]) -> str:
    """Push the plan's branch after a step's commit, judged like a push from the shell, and keep it.

    Args:
        port: the ledger port.
        sid: the session.
        ticket: the session's ticket after the commit.
        plan: the plan in force.
        repo: the repository's root.
        judge: the rules' verdict on a git command; None pushes nothing.

    Returns:
        "Pushed <branch> (<sha>) to origin.", NOT_PUSHED with why, or "" when no push is due.
    """
    branch = branch_of(port, ticket, plan, repo) if judge is not None else ""
    if not branch:
        return ""
    words = ["push", "-u", "origin", branch]
    verdict = judge(repo, words)
    if refused(verdict) or asked(verdict):
        return NOT_PUSHED.format(why=(verdict.reason or "the rules stopped it")[:300])
    code, out = run_git(repo, words)
    if code != 0:
        return NOT_PUSHED.format(why=f"exit {code}: {out.strip()[-300:]}")
    sha = head(repo)
    audit(port, sid, ticket, "push", repo, branch, sha)
    return f"Pushed {branch} ({(sha or '')[:12]}) to origin."


def after_step(text: str, port: PlanStore, sid: str, ticket: Ticket, plan: ApprovedPlan, repo: str,
               judge: Optional[GitJudge]) -> str:
    """A step's answer with its push (push) said on the line under it.

    Args:
        text: step_done's answer.
        port: the ledger port.
        sid: the session.
        ticket: the session's ticket after the commit or adoption.
        plan: the plan in force.
        repo: the repository's root.
        judge: the rules' verdict on a git command; None pushes nothing.

    Returns:
        The text, and the push's line when a push was due.
    """
    line = push(port, sid, ticket, plan, repo, judge)
    return f"{text}\n{line}" if line else text
