"""Shipping a plan's change (docs 04, section 6): git.commit commits named files of the plan (the step does not move:
step_done then adopts the commit), git.push pushes the plan's branch of a unit in deliver, git.mr_open opens its merge
request after the user's Yes on the full text. Each is refused with a code and why; push and merge request are kept in
pl_git_audit (chained)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from collections.abc import Iterable
from collections.abc import Callable
from typing import Any, Optional

from harness.utils.contracts import asked, refused
from harness.utils.git.github import GitHubError, repo_of
from harness.utils.ledger import plannotes
from harness.utils.orchestra import land
from harness.utils.orchestra.doorbell import GREEN, NONE, RED, ci_state
from harness.utils.orchestra.draft import ready_pr
from harness.utils.plan import home
from harness.utils.plan.item_checks import repo_key
from harness.utils.git.asks import take
from harness.utils.git.branches import current
from harness.utils.git.commit import commit
from harness.utils.git.facts import blob, head, top
from harness.utils.git.gitlab import GitLabError, open_mr, project_of
from harness.utils.git.marks import banned_in, marks_in
from harness.utils.git.run import GitError, git, run_git
from harness.utils.orchestra.brief import child_subject
from harness.utils.plan.files import allows
from harness.utils.plan.stop import is_code
from harness.utils.plan import tickets
from harness.utils.plan.tickets import DELIVER
from harness.utils.shapes import ApprovedPlan, CommitJudge, GitJudge, PlanStore, Ticket

ALLOW_LABEL, NO_LABEL = "Allow", "Deny"
MR_HEAD = "Open MR"
MR_RE = re.compile("^Open MR .+ \\[(?P<code>m[0-9a-f]{12})\\]\\?")
HEAD_WAITS = (2, 3, 4, 5)  # seconds to wait before each re-read of a pull request's head after a push (14 s in all)
pause = time.sleep  # the waits go through here, so the tests run with no real sleep


class ShipError(ValueError):
    """git.commit, git.push or git.mr_open refuses; the message starts with the refusal's code where it has one."""


def in_force(port: PlanStore, sid: str) -> tuple[Ticket, ApprovedPlan]:
    """The session's ticket and its plan in force.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id.

    Returns:
        (the ticket, its plan with its grants).

    Raises:
        ShipError: no plan in force in the session.
    """
    found = tickets.in_force(port, sid)
    if found is None:
        raise ShipError("git-commit-no-plan: no plan in force in this session; present a light plan")
    return found


def git_commit(port: PlanStore, sid: str, files: list[str], message: Optional[str], judge: CommitJudge) -> str:
    """Commit the named files (paths from the plan's root) of the session's plan.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id.
        files: the files to commit, from the plan's root (never ., a folder or outside it).
        message: the commit message.
        judge: judge(repo, files, message) -> the rules' verdict on the commit.

    Returns:
        The text for the model: "Committed <sha> (<files>). ..."; the commit is noted for step_done.

    Raises:
        ShipError: bad files or message, no plan, a protected branch, a file outside the plan, a code file no green
            verify saw, or a rule stops it.
        GitError: git fails while committing.
    """
    if not isinstance(files, list) or not files or not all(isinstance(f, str) and f.strip() for f in files):
        raise ShipError("files is a list of paths from the plan's root")
    text = str(message or "").strip()
    if not text:
        raise ShipError("the message is empty")
    ticket, plan = in_force(port, sid)
    text = child_subject(ticket.get("child") or {}, text)  # a child's commit names its issue, as step_done's (run 6)
    repo = top(plan["root"])
    if not repo:
        raise ShipError(f"the plan's root {plan['root']} is not in a git repository")
    if port.protected(current(repo), repo):
        raise ShipError(f"git-commit-protected-branch: {current(repo)} is protected")
    rels = []
    for f in files:
        rel = os.path.normpath(f).replace("\\", "/")
        if rel in (".", "") or rel.startswith("..") or os.path.isabs(f) or os.path.isdir(os.path.join(plan["root"], rel)):
            raise ShipError(f"{f}: name files from the plan's root, never ., a folder or a path outside it")
        if not allows(plan, rel):
            raise ShipError(f"git-commit-outside-plan: {rel} is not a file of the plan")
        rels.append(rel)
    green = port.green_receipt(plan)
    unverified = [r for r in rels if is_code(r) and (green or {}).get("files", {}).get(r) != blob(plan["root"], r)]
    if unverified:
        raise ShipError(f"git-commit-unverified: {', '.join(unverified)} changed since the last green verify")
    prefix = os.path.relpath(os.path.realpath(plan["root"]), os.path.realpath(repo)).replace("\\", "/")
    paths = [r if prefix == "." else f"{prefix}/{r}" for r in rels]
    verdict = judge(repo, paths, text)
    if refused(verdict) or asked(verdict):
        raise ShipError(verdict.reason)
    sha = commit(repo, paths, text)
    port.note_commit(sid, plan, repo, sha)
    return f"Committed {sha[:12]} ({', '.join(rels)}). The step does not move: call step_done to end it."


def git_push(port: PlanStore, sid: str, judge: GitJudge) -> str:
    """Push the branch of the session's unit plan to origin.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id whose plan is pushed.
        judge: judge(repo, words) -> the rules' verdict on `git <words>` in repo.

    Returns:
        The text for the model: "Pushed <branch> (<sha>) to origin." plus git's output.

    Raises:
        ShipError: not in deliver, the home repo, a protected branch, a rule stops it, or git fails.
    """
    ticket, plan = in_force(port, sid)
    repo = top(plan["root"])
    if not repo:
        raise ShipError(f"the plan's root {plan['root']} is not in a git repository")
    if port.is_home(repo):
        raise ShipError("git-home-never-pushes: the home, the repository of the harness, never pushes")
    if ticket["phase"] != DELIVER:
        raise ShipError(f"git-push-wrong-phase: a plan pushes in Deliver, after its last step (it is in {ticket['phase']})")
    branch = current(repo)
    if not branch or port.protected(branch, repo):
        raise ShipError(f"git-push-protected-branch: {branch or 'a detached HEAD'} is not a branch of the plan")
    verdict = judge(repo, ["push", "-u", "origin", branch])
    if refused(verdict) or asked(verdict):
        raise ShipError(verdict.reason)
    code, out = run_git(repo, ["push", "-u", "origin", branch])
    if code != 0:
        raise ShipError(f"git push failed (exit {code}): {out.strip()[-500:]}")
    audit(port, sid, ticket, "push", repo, branch, head(repo))
    return f"Pushed {branch} ({head(repo)[:12]}) to origin.\n{out.strip()[-1000:]}"


def base_branch(plan: ApprovedPlan, origin: str) -> str:
    """The branch the plan's pull request must go into: the base of the plan's repo that is the clone's origin (else
    the only repo, else main).

    Args:
        plan: the plan in force (its repos name each base).
        origin: the URL of the clone's origin remote.

    Returns:
        The branch name.
    """
    repos = plan.get("repos") or {}
    spec = next((s for s in repos.values() if origin and repo_key(s.get("url", "")) == repo_key(origin)), None)
    if spec is None and len(repos) == 1:
        spec = next(iter(repos.values()))
    return str((spec or {}).get("base") or "main")


def head_of(found: dict) -> str:
    """The head commit sha of a pull request as GitHub answered it ("" when none).

    Args:
        found: the pull request's JSON.

    Returns:
        The sha, or "".
    """
    return str((found.get("head") or {}).get("sha") or "")


def plan_merge(port: PlanStore, sid: str, pr: object, github: Callable[..., Any], folder: str = "",
               into: str = "") -> str:
    """Merge the plan's own pull request on green CI, or with no CI at all (each step's green verify in the session is
    then the check: plan 106), at the plan's last commit, into the plan's base; a plan without children then closes
    delivered (the merge is its delivery), and a delegated parent's plan stays open for orchestra close. The user's
    approval of the plan covers this merge: it runs in harness code, as accept's does.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id.
        pr: the pull request's number.
        github: call(method, path, fields?) -> the JSON answer (utils/git/github.call).
        folder: the store's Drive folder; "" when none is set.
        into: the session's working folder, where the plan-close copy is made.

    Returns:
        The merge commit, and for a closed plan the plan-close ledger copy (utils/orchestra/land.own_copy).

    Raises:
        ShipError: no plan in force, not in Deliver, a bad pull request number, the pull request closed, its head not
            the plan's last commit, another base, CI red, running or not started yet (nothing is merged), or GitHub
            refuses.
    """
    ticket, plan = in_force(port, sid)
    if ticket["phase"] != DELIVER:
        raise ShipError(f"merge-wrong-phase: a plan merges in Deliver, after its last step (it is in {ticket['phase']})")
    try:
        number = int(str(pr).strip().lstrip("#"))
    except ValueError:
        number = 0
    if number < 1:
        raise ShipError("merge-bad-pr: pr is the number of the plan's pull request")
    running = land.waiting(ticket)
    if running:  # plan 191: the control pull request merged first ended the watch a child's handback review needed
        raise ShipError(f"merge-children-running: {', '.join(running)} still run: each child's handback review lands on "
                        "your control pull request and wakes you only while it is open; merge it once every child is "
                        "merged or forgotten; nothing is merged")
    repo = top(plan["root"])
    origin = home.origin_of(plan["root"]) if repo else ""
    try:
        slug = repo_of(origin)
    except GitHubError as e:
        raise ShipError(f"merge-no-github: the plan's repository has no GitHub origin ({e})") from e
    last = (ticket.get("commits") or [""])[-1]
    path = f"repos/{slug}/pulls/{number}"
    try:
        found = github("GET", path) or {}
        for wait in HEAD_WAITS:  # GitHub may still be moving the head to the push: read again, a few seconds apart
            if not last or found.get("state") != "open" or found.get("merged") or head_of(found) == last:
                break
            pause(wait)
            found = github("GET", path) or {}
        head, base = head_of(found), str((found.get("base") or {}).get("ref") or "")
        if found.get("state") != "open" or found.get("merged"):
            raise ShipError(f"merge-pr-closed: #{number} is {'merged' if found.get('merged') else found.get('state')}: "
                            "nothing is merged")
        if not last or head != last:
            raise ShipError(f"merge-head-moved: the head of #{number} is {head[:12] or 'unknown'}, not the plan's last "
                            f"commit {last[:12] or 'none'}: push the plan's branch, then merge again")
        want = base_branch(plan, origin)
        if base != want:
            raise ShipError(f"merge-wrong-base: #{number} goes into {base or 'unknown'}, not {want}: nothing is merged")
        state, failed = ci_state(github, slug, head)
        parent = bool(plan.get("children"))
        if state == RED:
            raise ShipError(f"merge-ci-red: CI of #{number} is red ({', '.join(failed)}): fix it, push, then merge again")
        if state not in (GREEN, NONE):  # no CI at all: each step's green verify in the session is the check
            raise ShipError(f"merge-ci-wait: CI of #{number} is {state}"
                            + (f" ({'; '.join(failed)})" if failed else "")
                            + ": wait for it to be green, then merge again; nothing is merged")
        if found.get("draft"):
            ready_pr({"repo": slug, "number": number, "node": found.get("node_id")}, github)
        done = github("PUT", f"{path}/merge", {"merge_method": "merge", "sha": head,
                                               "commit_title": f"Merge pull request #{number} of plan {tickets.number(ticket)}"}) or {}
    except GitHubError as e:
        raise ShipError(f"merge-github: #{number} was not merged ({str(e)[-200:]}): nothing is merged") from e
    merged = str(done.get("sha") or "")
    land.merged_note(port, sid, ticket, number, found.get("title"), slug)  # the merge is kept: number, plan, desk
    ci = "no CI ran on it: each step's green verify was the check" if state == NONE else "CI green"
    audit(port, sid, ticket, "merge", repo, current(repo) if repo else "", head, remote_ref=f"{slug}#{number}")
    line = f"Merged #{number} into {base} at {head[:12]} ({ci}); merge commit {merged[:12]}."
    if parent:
        return f"{line} The plan stays open: run('orchestra', 'close', {{}}) ends it when every child is merged."
    port.close_plan(sid, ticket, tickets.DELIVERED, [f"Merged #{number} into {base}, merge commit {merged}; {ci}."])
    return "\n".join([line, f"Plan {tickets.number(ticket)} ({ticket['draft']}) is delivered."]  # its number, not a revision's id
                     + ([land.own_copy(port, sid, folder, into)] if folder else [])
                     + [plannotes.review_call(ticket["draft"], tickets.number(ticket))])  # a review at every close


def mr_code(repo: str, branch: str, target: str, title: str, description: str) -> str:
    """The code of exactly one merge request text.

    Args:
        repo: the repository's root.
        branch: the source branch.
        target: the target branch.
        title: the merge request's title.
        description: its description.

    Returns:
        "m" and 12 hex characters of the sha256 of all five.
    """
    return "m" + hashlib.sha256(json.dumps([str(repo), branch, target, title, description]).encode()).hexdigest()[:12]


def mr_open(port: PlanStore, sid: str, title: Optional[str], description: Optional[str], target: str,
            banned: Iterable[str] = ()) -> str:
    """Open the merge request of the session's pushed plan branch, once the user allowed exactly its text.

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id.
        title: the merge request's title, one line of at most 200 characters.
        description: its description.
        target: the branch to merge into.
        banned: the project's banned words.

    Returns:
        The text for the model: the form question to ask when the one-use pass is missing, else
        "Merge request !<iid> opened: <url>".

    Raises:
        ShipError: no plan, a bad title or description, an AI mark or banned word, the branch not pushed, or GitLab
            fails.
    """
    ticket, plan = in_force(port, sid)
    repo = top(plan["root"])
    title, description = str(title or "").strip(), str(description or "").strip()
    if not title or "\n" in title or len(title) > 200 or not description:
        raise ShipError("a merge request has a one-line title (200 characters at most) and a description")
    marks = marks_in(title + "\n" + description) + [f"the banned word {w}" for w in banned_in(title + " " + description, banned)]
    if marks:
        raise ShipError(f"the merge request text holds {', '.join(marks)}: write it as the author of the change")
    branch = current(repo) if repo else ""
    try:
        pushed = git(repo, "rev-parse", f"origin/{branch}").strip()
    except GitError:
        pushed = ""
    if not branch or pushed != head(repo):
        raise ShipError(f"push {branch or 'the branch'} first (git.push): the merge request opens on what origin holds")
    code = mr_code(repo, branch, target, title, description)
    if not take(port, code):
        q = f'{MR_HEAD} {branch} \u2192 {target}: "{title}" [{code}]?\n{description}'
        return (f"The user confirms the full text first. Ask now with AskUserQuestion, one question, exactly:\n{q}\n"
                f"Options: \"{ALLOW_LABEL}\", \"{NO_LABEL}\". Never fill in the answer. Then run mr_open again with the "
                f"same text.")
    try:
        api, project = project_of(git(repo, "remote", "get-url", "origin").strip())
        mr = open_mr(api, project, branch, target, title, description)
    except (GitLabError, GitError) as e:
        raise ShipError(f"the merge request was not opened: {e}") from e
    audit(port, sid, ticket, "mr", repo, branch, head(repo), remote_ref=str(mr.get("web_url", "")))
    return f"Merge request !{mr.get('iid')} opened: {mr.get('web_url')}"


def mr_accepts(port: PlanStore, answers: dict[str, str]) -> list[str]:
    """Keep the user's Yes to a merge request form as a one-use pass of exactly that text (its code).

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        answers: {form question: the label the user chose} of an AskUserQuestion call.

    Returns:
        One GATE note per merge request question answered Allow; [] when none was.
    """
    notes = []
    for q, label in (answers or {}).items():
        m = MR_RE.match(str(q))
        if m and str(label).strip() == ALLOW_LABEL:
            port.write(lambda con, rec, code=m["code"]: con.execute(
                "INSERT OR REPLACE INTO pl_asks (sid, key, at, used) VALUES ('', ?, ?, 0)", (code, int(time.time() * 1000))))
            notes.append(f"GATE: the user confirms the merge request [{m['code']}]; run mr_open again, once.")
    return notes


def audit(port: PlanStore, sid: str, ticket: Ticket, kind: str, repo: str, branch: str, sha: Optional[str],
          remote_ref: Optional[str] = None) -> None:
    """Keep a push or a merge request in pl_git_audit (a chained row).

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        sid: the Claude Code session id.
        ticket: the ticket of the plan.
        kind: "push" or "mr".
        repo: the repository's root.
        branch: the local branch.
        sha: the commit pushed (HEAD).
        remote_ref: the remote ref, or the merge request's URL; None for the branch.
    """
    port.write(lambda con, rec: rec.insert(con, "pl_git_audit", {
        "uid": uuid.uuid4().hex, "sid": sid, "kind": kind, "tickets": json.dumps([ticket["id"]]), "repo": repo,
        "local_ref": branch, "base": ticket["plan"].get("base"), "source": "mcp", "sha": sha, "remote": "origin",
        "remote_ref": remote_ref or branch, "remote_sha": sha, "files": "[]", "at": int(time.time() * 1000)}))
