"""Draft: the draft pull request of a child (docs/system.md section 13, part 5), the place of its talk with the
parent (comments, utils/orchestra/talk.py). At spawn, the parent's harness makes the child's branch from the unit's
base with one start commit "#N <name>: start" that adds the child's locked acceptance tests (utils/orchestra/
locked.texts; with none it is empty: GitHub opens no pull request without a commit) and opens one draft pull request
from it into the unit's base; it is kept in the ticket (DRAFTS). There is no plan branch. The parent watches it
(mcp__claude-code-remote__subscribe_pr_activity), so a CI result on any push of the child wakes it: the hook records
that watch from the tool's answer (watch_seen), and started waits for it when the plan is locked (unwatched). accept
makes the draft ready (ready) and merges it into the base."""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from typing import Any, Optional

from harness.utils.contracts import Event, now
from harness.utils.git.facts import top
from harness.utils.git.github import GitHubError, repo_of
from harness.utils.git.run import GitError, git
from harness.utils.ledger.recorder import Recorder
from harness.utils.orchestra.brief import branch, subject
from harness.utils.orchestra.fetch import FetchError, put_files
from harness.utils.orchestra.issues import ISSUES
from harness.utils.orchestra.locked import LOCK, in_unit, on_origin, texts
from harness.utils.plan import tickets
from harness.utils.shapes import Card, PlanStore, Ticket

DRAFTS = "drafts"  # the ticket's key: {name: {repo, number, url, node, watched?}}
CONTROL = "control"  # the ticket's key: {repo, number, url, node, branch}: the one pull request the parent watches
WATCH = "mcp__claude-code-remote__subscribe_pr_activity"
OTHER = re.compile(r"already\s+watch|another\s+(?:claude\s+)?(?:session|agent)", re.I)  # the events go elsewhere
READY = "mutation {{ markPullRequestReadyForReview(input: {{pullRequestId: \"{node}\"}}) {{ pullRequest {{ isDraft }} }} }}"
READY_ROUTE = "repos/{repo}/pulls/{number}/ccr/ready_for_review"  # the cloud proxy's route when it refuses GraphQL


class DraftError(ValueError):
    """The draft pull request cannot be opened; the message says why."""


def open_draft(port: PlanStore, sid: str, card: Card, unit: dict[str, Any], github: Callable[..., Any]) -> dict[str, Any]:
    """The child's draft pull request into its unit's base: opened once, after the start commit that adds the child's
    locked tests (empty when it has none), and kept. Every child gets one.

    Args:
        port: the ledger port.
        sid: the parent's session.
        card: the child's card.
        unit: its unit's spec {repo, path, verify, base} (card.unit_spec).
        github: call(method, path, fields?) -> the JSON answer (utils/git/github.call).

    Returns:
        The draft {repo, number, url, node}.

    Raises:
        DraftError: a locked plan's child with no issue yet, no repository URL, the start commit cannot be pushed, or
            GitHub refuses.
    """
    ticket, name = port.ticket(sid), card["name"]
    held = (ticket.get(DRAFTS) or {}).get(name)
    if held:
        return dict(held)
    lock = bool(ticket.get(LOCK))
    issue = ((ticket.get(ISSUES) or {}).get("children") or {}).get(name) or {}
    if lock and not issue:
        raise DraftError(f"{name} has no issue yet: lock, then tickets, then spawn")
    into = unit.get("base") or "main"
    tests = {in_unit(unit, p): text for p, text in texts(port, ticket).items() if p in card.get("acTests", [])}
    plan, root = ticket["plan"], top(ticket["plan"]["root"]) or ""
    url = unit.get("repo") or (git(root, "config", "--get", "remote.origin.url").strip() if root else "")
    ref, number = branch(tickets.number(ticket), name), issue.get("number")
    if not on_origin(unit, root, ref):
        message = (f"{subject(number, name, 'start') if number else name + ': start'}\n\nThe orchestrator made this "
                   f"branch from {into} so its draft pull request could open"
                   + ("; it adds the locked acceptance tests." if tests else "; it changes no file.")
                   + (f" Issue #{number}: {issue.get('url')}" if number else ""))
        try:
            put_files(unit, root, into, tests, message, target=ref)  # GitHub needs a commit to open the draft
        except FetchError as e:
            raise DraftError(f"the start commit of {name} was not pushed: {str(e)[-300:]}") from e
    try:
        made = github("POST", f"repos/{repo_of(url)}/pulls", {
            "head": ref, "base": into, "title": f"[p{plan['id']}] {name}: {card['goal']}"[:200], "draft": True,
            "body": f"The work of child {name}" + (f" for issue #{number}" if number else "") + f", into {into}. A "
                    "draft until the orchestrator accepts it; the talk of child and orchestrator is in its comments."})
    except GitHubError as e:
        raise DraftError(f"the draft pull request of {name} was not opened: {str(e)[-300:]}") from e
    entry = {"repo": repo_of(url), "number": made.get("number"), "url": made.get("html_url"), "node": made.get("node_id")}

    def keep(con: sqlite3.Connection, rec: Recorder) -> None:
        fresh = tickets.latest(con, sid)
        tickets.save(con, {**fresh, DRAFTS: {**(fresh.get(DRAFTS) or {}), name: entry}})
    port.write(keep)
    return entry


def open_control(port: PlanStore, sid: str, unit: dict[str, Any], github: Callable[..., Any]) -> dict[str, Any]:
    """The parent's control pull request: branch plan/p<N> from the unit's base with one empty start commit, and one
    draft pull request from it into that base; kept in the ticket (CONTROL). The parent watches only this one: the
    orders to the children come as reviews on it. A second call opens no second one.

    Args:
        port: the ledger port.
        sid: the parent's session.
        unit: the unit's spec {repo, path, verify, base} the control branch is cut from.
        github: call(method, path, fields?) -> the JSON answer.

    Returns:
        The control pull request {repo, number, url, node, branch}.

    Raises:
        DraftError: no repository URL, the start commit cannot be pushed, or GitHub refuses.
    """
    ticket = port.ticket(sid)
    if ticket.get(CONTROL):
        return dict(ticket[CONTROL])
    plan, root = ticket["plan"], top(ticket["plan"]["root"]) or ""
    into, number = unit.get("base") or "main", tickets.number(ticket)
    url = unit.get("repo") or (git(root, "config", "--get", "remote.origin.url").strip() if root else "")
    ref = f"plan/p{number}"
    if not on_origin(unit, root, ref):
        try:
            put_files(unit, root, into, {}, f"p{number}: start of the control pull request\n\nThe orchestrator made "
                      f"this branch from {into}; it changes no file.", target=ref)
        except FetchError as e:
            raise DraftError(f"the start commit of the control branch {ref} was not pushed: {str(e)[-300:]}") from e
    try:
        made = github("POST", f"repos/{repo_of(url)}/pulls", {
            "head": ref, "base": into, "title": f"[p{plan['id']}] control of plan {number}"[:200], "draft": True,
            "body": f"The control pull request of plan {number}: the orchestrator watches this one only; its orders "
                    "to the children come as reviews here. It is never merged."})
    except GitHubError as e:
        raise DraftError(f"the control pull request of plan {number} was not opened: {str(e)[-300:]}") from e
    entry = {"repo": repo_of(url), "number": made.get("number"), "url": made.get("html_url"),
             "node": made.get("node_id"), "branch": ref}

    def keep(con: sqlite3.Connection, rec: Recorder) -> None:
        fresh = tickets.latest(con, sid)
        tickets.save(con, {**fresh, CONTROL: entry})
    port.write(keep)
    return entry


def control_start(repo: str, ticket: Ticket, expected: str) -> str:
    """Where the parent's step_done may stand: on its control branch, the empty start commit open_control made on the
    plan's base counts as the base itself. Only that branch, only a commit that changes no file, only one made on
    `expected`; any other commit is still a move of the repository.

    Args:
        repo: the parent's clone.
        ticket: the parent's ticket (its CONTROL entry names the branch).
        expected: the plan's last commit (or its base).

    Returns:
        The start commit when it counts, else `expected`.
    """
    branch_name = (ticket.get(CONTROL) or {}).get("branch")
    if not branch_name or not expected:
        return expected
    try:
        if git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() != branch_name:
            return expected
        head_sha = git(repo, "rev-parse", "HEAD").strip()
        if git(repo, "rev-parse", f"{head_sha}^").strip() != expected:
            return expected
        if git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", head_sha).strip():
            return expected
    except GitError:
        return expected
    return head_sha


def watch_seen(port: PlanStore, event: Event) -> list[str]:
    """At the answer of WATCH in the parent's session: record the watch of the draft it names (watched, the time).
    An answer that says another session or agent watches the pull request records nothing: its events go there.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of an MCP tool.

    Returns:
        A note for the model when a draft of this session was named; [] otherwise.
    """
    if event.kind != "PostToolUse" or not str(event.tool or "").endswith(WATCH[WATCH.rindex("__"):]) \
            or not event.session:
        return []
    args = event.input or {}
    slug, number = f"{args.get('owner')}/{args.get('repo')}".lower(), str(args.get("pullNumber"))
    ticket = port.ticket(event.session) or {}
    role = ticket.get("child")
    if isinstance(role, dict) and role.get("name"):
        return child_watch_seen(port, event, role, slug, number)
    held = ticket.get(DRAFTS) or {}
    name = next((n for n, d in held.items() if str(d.get("repo")).lower() == slug and str(d.get("number")) == number), "")
    if not name:
        return []
    if OTHER.search(json.dumps(event.response, ensure_ascii=False) if not isinstance(event.response, str)
                    else event.response):
        return [f"The draft pull request #{number} of {name} is watched by another session or agent: its CI results "
                "will not wake you. Stop that watch, then watch it here again."]

    def keep(con: sqlite3.Connection, rec: Recorder) -> None:
        fresh = tickets.latest(con, event.session)
        drafts = dict(fresh.get(DRAFTS) or {})
        drafts[name] = {**drafts.get(name, {}), "watched": now()}
        tickets.save(con, {**fresh, DRAFTS: drafts})
    port.write(keep)
    return [f"The harness recorded your watch of the draft pull request #{number} of {name}: started may record it."]


def unwatched_words(port: PlanStore, sid: str) -> str:
    """What take answers while the child's own draft is not watched: the call that watches it, first, and no plan. A
    child whose brief names no draft is never held.

    Returns:
        The words; "" when the session is no child, its brief names no draft, or its watch is recorded.
    """
    role = (port.ticket(sid) or {}).get("child") or {}
    pr, record = (role.get("record") or {}).get("pr") or {}, role.get("record") or {}
    if not (role.get("name") and pr.get("repo") and pr.get("number")) or record.get("watched"):
        return ""
    return (f"Watch your draft pull request first, so the CI results of your pushes wake you: {WATCH} "
            f"{json.dumps(watch_call(pr))}. Then run('orchestra', 'take') again: it registers you and opens your "
            "card plan. No plan is open yet.")


def child_watch_seen(port: PlanStore, event: Event, role: dict[str, Any], slug: str, number: str) -> list[str]:
    """At the answer of WATCH in a child's session: when it names the child's own draft (its brief's), record the watch
    in the role's record (watched, the time); take then registers and opens the plan. An answer that says another
    session or agent watches it records nothing: take still holds.

    Returns:
        A note for the model; [] when the call names another pull request.
    """
    pr = (role.get("record") or {}).get("pr") or {}
    if str(pr.get("repo")).lower() != slug or str(pr.get("number")) != number:
        return []
    answer = event.response if isinstance(event.response, str) else json.dumps(event.response, ensure_ascii=False)
    if OTHER.search(answer):
        return [f"Your draft pull request #{number} is watched by another session or agent: its CI results will not "
                "wake you, and take holds until you watch it here. Stop that watch, then watch it again."]

    def keep(con: sqlite3.Connection, rec: Recorder) -> None:
        fresh = tickets.latest(con, event.session)
        fchild = dict(fresh.get("child") or {})
        fchild["record"] = {**(fchild.get("record") or {}), "watched": now()}
        tickets.save(con, {**fresh, "child": fchild})
    port.write(keep)
    return [f"The harness recorded your watch of your draft pull request #{number}: run('orchestra', 'take') now."]


def unwatched(ticket: Ticket, name: str) -> str:
    """Why a child of a plan with locked tests may not be recorded as started yet: its draft is not watched.

    Args:
        ticket: the parent's ticket.
        name: the child's name.

    Returns:
        The refusal with the call to make; "" when the plan has neither a lock nor an issue for this child (a child
        registered by its issue with no lock is held to the watch too), or the draft is watched.
    """
    if not ticket.get(LOCK) and not ((ticket.get(ISSUES) or {}).get("children") or {}).get(name):
        return ""
    held = (ticket.get(DRAFTS) or {}).get(name)
    if not held:
        return f"{name} has no draft pull request yet: run('orchestra', 'spawn', {{name: '{name}'}}) first"
    if held.get("watched"):
        return ""
    return (f"watch the draft pull request #{held.get('number')} of {name} first, so its CI results wake you: "
            f"{WATCH} {json.dumps(watch_call(held))}; then record the child again")


def ready(ticket: Ticket, name: str, github: Callable[..., Any]) -> Optional[dict[str, Any]]:
    """Turn the child's draft into a pull request ready for review: the one pull request accept keeps and land merges.
    GitHub's GraphQL markPullRequestReadyForReview first; when it is refused, READY_ROUTE (the cloud proxy refuses
    GraphQL with 403 and names that route: live run 2).

    Args:
        ticket: the parent's ticket.
        name: the child's name.
        github: call(method, path, fields?) -> the JSON answer.

    Returns:
        {number, html_url} of the pull request; None when the child has no draft.

    Raises:
        GitHubError: GitHub refuses both (the error of the route), or GraphQL when the draft names no repo and number.
    """
    held = (ticket.get(DRAFTS) or {}).get(name)
    if not held:
        return None
    ready_pr(held, github)
    return {"number": held.get("number"), "html_url": held.get("url")}


def ready_pr(pr: dict[str, Any], github: Callable[..., Any]) -> None:
    """Mark one draft pull request ready for review: GitHub's GraphQL markPullRequestReadyForReview when its node is
    known, else (or when GraphQL is refused) READY_ROUTE. The parent's check (ready) and the child's handback
    (work.handback, which knows only {repo, number, url} from its brief) both make a draft ready here.

    Args:
        pr: the draft {repo, number, url?, node?}.
        github: call(method, path, fields?) -> the JSON answer.

    Raises:
        GitHubError: GitHub refuses (the error of the route, or of GraphQL when the draft names no repo and number).
    """
    if pr.get("node"):
        try:
            github("POST", "graphql", {"query": READY.format(node=pr["node"])})
            return
        except GitHubError:
            if not (pr.get("repo") and pr.get("number")):
                raise
    if pr.get("repo") and pr.get("number"):
        github("POST", READY_ROUTE.format(repo=pr["repo"], number=pr["number"]), {})


def watch_call(entry: dict[str, Any]) -> dict[str, Any]:
    """The arguments of the call that watches a draft (WATCH).

    Args:
        entry: the draft {repo, number, ...}.

    Returns:
        {owner, repo, pullNumber}.
    """
    owner, _, repo = str(entry["repo"]).partition("/")
    return {"owner": owner, "repo": repo, "pullNumber": entry["number"]}
