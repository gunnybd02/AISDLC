"""Tidy: a child's GitHub issue and draft end with it (plan 179: 96 child issues and 9 drafts stayed open, as nothing
closed them). accept closes the child's issue as completed once its merge is done (the merge closes the draft). The
plan's close closes the issue and the open draft of each forgotten child as not planned, and, for a plan closed with
nothing delivered, its control pull request. forget closes nothing at once: a forgotten child may be spawned again on
its issue and draft. A released child's issue and draft are the user's, with its session. GitHub's refusal is one line
of the answer, never an error: the merge or the close is done already."""
from __future__ import annotations

from typing import Any, Callable, Optional

from harness.utils.git.github import GitHubError
from harness.utils.orchestra.draft import CONTROL, DRAFTS
from harness.utils.shapes import Ticket

ISSUES = "issues"  # the ticket's key of the children's issues (utils/orchestra/issues.ISSUES; that module imports much)
FORGOTTEN = "forgotten"  # utils/orchestra/crew.FORGOTTEN
COMPLETED, NOT_PLANNED = "completed", "not_planned"


def close_issue(github: Callable[..., Any], repo: str, number: int, reason: str) -> str:
    """Close one issue with its reason.

    Args:
        github: call(method, path, fields) -> the JSON answer.
        repo: the repository's slug (owner/name).
        number: the issue's number.
        reason: COMPLETED or NOT_PLANNED.

    Returns:
        One line: closed, or why it stays open.
    """
    try:
        github("PATCH", f"repos/{repo}/issues/{int(number)}", {"state": "closed", "state_reason": reason})
    except GitHubError as e:
        return f"Its issue #{number} stays open: GitHub refused ({str(e)[-160:]})."
    return f"Its issue #{number} is closed ({reason.replace('_', ' ')})."


def close_pull(github: Callable[..., Any], repo: str, number: int, what: str = "draft") -> str:
    """Close one pull request, unmerged.

    Args:
        github: call(method, path, fields) -> the JSON answer.
        repo: the repository's slug.
        number: the pull request's number.
        what: how the line names it (draft, control pull request).

    Returns:
        One line: closed, or why it stays open.
    """
    try:
        github("PATCH", f"repos/{repo}/pulls/{int(number)}", {"state": "closed"})
    except GitHubError as e:
        return f"Its {what} #{number} stays open: GitHub refused ({str(e)[-160:]})."
    return f"Its {what} #{number} is closed."


def held(entry: Any) -> Optional[tuple[str, int]]:
    """(repo, number) of an issue or pull request the ticket keeps, or None."""
    if isinstance(entry, dict) and entry.get("repo") and entry.get("number"):
        return str(entry["repo"]), int(entry["number"])
    return None


def accepted(ticket: Ticket, name: str, github: Optional[Callable[..., Any]]) -> str:
    """After a child's merge: its issue closed as completed.

    Args:
        ticket: the parent's ticket.
        name: the child's name.
        github: call(method, path, fields); None closes nothing.

    Returns:
        One line, or "" when there is no issue or no github.
    """
    issue = held(((ticket.get(ISSUES) or {}).get("children") or {}).get(name))
    return close_issue(github, *issue, COMPLETED) if github and issue else ""


def closed(ticket: Ticket, github: Optional[Callable[..., Any]], nothing: bool) -> list[str]:
    """At the plan's close: the issue and open draft of each forgotten child closed as not planned, and with nothing
    delivered the control pull request too. A released child's are left to the user.

    Args:
        ticket: the parent's ticket (its crew, issues, drafts and control).
        github: call(method, path, fields); None closes nothing.
        nothing: the plan closes with nothing delivered.

    Returns:
        One line per child or pull request touched.
    """
    if not github:
        return []
    lines, issues, drafts = [], (ticket.get(ISSUES) or {}).get("children") or {}, ticket.get(DRAFTS) or {}
    for name, entry in sorted((ticket.get("crew") or {}).items()):
        if (entry or {}).get("state") != FORGOTTEN:
            continue
        said = [close_issue(github, *issue, NOT_PLANNED)] if (issue := held(issues.get(name))) else []
        said += [close_pull(github, *pr)] if (pr := held(drafts.get(name) or entry.get("pr"))) else []
        if said:
            lines.append(f"{name} (forgotten): " + " ".join(said))
    control = held(ticket.get(CONTROL))
    if nothing and control:
        lines.append(close_pull(github, *control, "control pull request").replace("Its ", "The plan's ", 1))
    return lines
