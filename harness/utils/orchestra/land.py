"""Land: how a delegated plan's children reach their base and how the plan ends (docs/05b-orchestra-cloud.md part 3,
the user's flow of 2026-11-20). Each child merges on its own: once its check is green (the project's CI not red, the
parent's own acceptance tests green on its pull request merged with the newest base), accept merges its pull request
at the tested commit into the base, tells the child to stop and gives its archive call. There is no plan branch and
no form 2: close ends the delegated plan when every child is merged or forgotten, its ledger copy is in the store, and
the parent's own files are committed."""
from __future__ import annotations

import fnmatch
import json
import os
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from harness.utils.contracts import now
from harness.utils.git.github import GitHubError
from harness.utils.ledger import copies, fetch, places, plannotes
from harness.utils.ledger.db import LedgerError
from harness.utils.orchestra import crew, lanelife, lanes, orders, synced, tidy
from harness.utils.orchestra.card import unit_spec
from harness.utils.orchestra.draft import DRAFTS, ready
from harness.utils.orchestra.review import ReviewError, child_of, set_entry
from harness.utils.plan import tickets
from harness.utils.sessions import cloud
from harness.utils.shapes import Card, PlanStore, Ticket

MERGED = "merged"
GONE = (crew.FORGOTTEN, crew.RELEASED, crew.REMOVED)  # children that end without a merge


def covers(card: Card, path: str) -> bool:
    """Whether a card covers a file: one of its change or test paths is it, a folder (ending in /) holding it, or a
    pattern matching it.

    Args:
        card: a child's card.
        path: a file of the plan.

    Returns:
        True when the child's work covers the file.
    """
    for p in list(card.get("change", [])) + list(card.get("tests", [])):
        if p == path or (p.endswith("/") and path.startswith(p)) or fnmatch.fnmatch(path, p):
            return True
    return False


def own_files(ticket: Ticket) -> list[str]:
    """The files of the delegated plan no card covers: the parent's own work. Only a card's change and test paths
    cover a file; the child writes its own tests, so none of them is a file of the parent.

    Args:
        ticket: the parent's ticket.

    Returns:
        Those files, in the plan's order.
    """
    plan, cards = ticket["plan"], ticket["plan"].get("children", [])
    return [f for f in plan.get("files", []) if not any(covers(c, f) for c in cards)]


def accept(port: PlanStore, sid: str, name: str, units: dict[str, Any], github: Callable[..., Any]) -> str:
    """Merge a child whose check is green this round: its pull request, at the commit the check tested, into the base
    it must go to (its unit's base). The child is told to stop first: its signed stop order is posted on its draft
    after the checks and before the merge, while it still watches the draft. The user's approval of the
    delegated plan covers this merge: it runs in harness code, so the merge gate (utils/forge/merges.py) writes no
    pass and still asks the user for any merge by the merge tool.

    Args:
        port: the ledger port.
        sid: the parent's session.
        name: the child's name.
        units: the declared units by name.
        github: call(method, path, fields) -> the JSON answer (utils/git/github.call).

    Returns:
        What was merged, the stop order's call and the archive call.

    Raises:
        ReviewError: no green check this round, no pull request, a head that moved since the check, another base, or
            GitHub refuses.
    """
    ticket, card, entry = child_of(port, sid, name)
    if entry.get("checkedAt") is None or entry.get("checkedAt") != entry.get("backs", 0):
        raise ReviewError(f"{name} has not passed a check this round: run('orchestra', 'check', {{name}}) first")
    tested = str((entry.get("lastCheck") or {}).get("sha") or "")
    held = (ticket.get(DRAFTS) or {}).get(name) or entry.get("pr") or {}
    if not held.get("repo") or not held.get("number"):
        raise ReviewError(f"{name} has no pull request to merge (spawn opens one for every child)")
    into = unit_spec(card, units).get("base", "main")  # no plan branch: a child merges into its unit base
    path = f"repos/{held['repo']}/pulls/{held['number']}"
    stop = ""
    try:
        pr = github("GET", path) or {}
        head, base = str((pr.get("head") or {}).get("sha") or ""), str((pr.get("base") or {}).get("ref") or into)
        if head != tested:
            raise ReviewError(f"the head of #{held['number']} moved since the check ({tested[:12]} -> {head[:12]}): "
                              f"run('orchestra', 'check', {{name: '{name}'}}) again")
        if base != into:
            raise ReviewError(f"#{held['number']} goes into {base}, not {into}: it is not merged")
        # The stop order goes out after the checks and before the merge, while the child still watches its draft.
        stop = orders.give(port, sid, name, "stop", github=github)
        if pr.get("draft"):
            ready(ticket, name, github)
        done = github("PUT", f"{path}/merge", {"merge_method": "merge", "sha": tested,
                                               "commit_title": f"Merge {name} (pull request #{held['number']})"}) or {}
    except GitHubError as e:
        told = (" The child was told to stop: its stop order is posted on its draft." if posted(stop) else "")
        raise ReviewError(f"#{held['number']} of {name} was not merged ({str(e)[-200:]}): check it again, or send it "
                          f"back.{told}") from e
    sha = str(done.get("sha") or "")
    merged_note(port, sid, ticket, held["number"], pr.get("title"), held["repo"], name)
    set_entry(port, sid, name, card, {"state": crew.ACCEPTED, MERGED: {"sha": sha, "at": now()},
                                      "pr": {"number": held["number"], "url": held.get("url"), "repo": held["repo"],
                                             "base": into}}, crew.ACCEPTED)
    lanelife.end_plan(port, str(entry.get("sid") or ""), "delivered")  # a lane's card plan ends with its merge (plan 195)
    archive = (f"Once its ledger copy is in the store (it uploads it at the stop order), archive its session: {cloud.ARCHIVE} "
               f"{json.dumps({'session_id': entry.get('sid')})}" if entry.get("sid") and not lanes.is_lane(entry["sid"])
               else "")
    return " ".join(x for x in (f"{name} accepted and merged: #{held['number']} into {into} at {tested[:12]} "
                                f"({sha[:12]}).", tidy.accepted(ticket, name, github), stop, archive) if x)


MR_MERGED = "mr.merged"  # pl_notes: target = the repository, key = the pull request's number, text = the merge as JSON


def merged_note(port: PlanStore, sid: str, ticket: Ticket, number: int, title: Any, repo: str, child: str = "") -> None:
    """Keep a merged pull request as a mr.merged note in the ledger: its number, title, merge time, repository, the
    plan's desk id, the plan's number (tickets.number: its first approval's, kept across revisions, as its branches,
    issues and store folder are named; a revision's own id linked #285 to no plan, plan 128) and the child's name (""
    for the plan's own pull request). Written only after GitHub merged it.

    Args:
        port: the ledger port.
        sid: the session that merged it.
        ticket: the ticket of the plan the merge belongs to.
        number: the pull request's number.
        title: the pull request's title as GitHub gave it.
        repo: the repository's slug (owner/name).
        child: the child's name; "" for the plan's own pull request.
    """
    text = json.dumps({"number": int(number), "title": str(title or ""), "mergedAt": now(), "repo": repo,
                       "desk": ticket.get("draft", ""), "plan": tickets.number(ticket) or None, "child": child},
                      sort_keys=True)
    port.write(lambda con, rec: con.execute(
        "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES (?, ?, ?, ?, ?, '', ?, ?)",
        (uuid.uuid4().hex, MR_MERGED, repo, str(int(number)), text, sid, now())))


def posted(stop: str) -> bool:
    """Whether orders.give's answer says the stop order was posted on the draft (not only the send_message call).

    Args:
        stop: the answer of orders.give.

    Returns:
        True when the order was posted as a review.
    """
    return stop.startswith("The signed order")


def waiting(ticket: Ticket) -> list[str]:
    """The children of the ticket's plan neither merged nor forgotten. The close waits for them, and so does plan.merge
    of the parent's own pull request (plan 191): each child's handback review lands on the control pull request, and
    merging it ends the watch that review wakes.

    Args:
        ticket: the parent's ticket.

    Returns:
        Their names, in the plan's order; [] for a plan with no children.
    """
    team = ticket.get("crew") or {}
    return [c["name"] for c in (ticket.get("plan") or {}).get("children") or []
            if not team.get(c["name"], {}).get(MERGED) and team.get(c["name"], {}).get("state") not in GONE]


def close(port: PlanStore, sid: str, folder: str = "", into: str = "",
          github: Optional[Callable[..., Any]] = None) -> str:
    """End the delegated plan: every child merged (accept) or forgotten, the parent's own files committed, and, with a
    store, each child's ledger copy there (utils/orchestra/synced.py) or waived by the user. No form 2 is asked. With
    github, each forgotten child's issue and draft are closed, and with nothing delivered the control pull request
    (utils/orchestra/tidy.py).

    Args:
        port: the ledger port.
        sid: the parent's session.
        folder: the store's Drive folder; "" when none is set.
        into: the session's working folder: the parent's plan-close copy is made there (own_copy); "" leaves the
            export to the model.
        github: call(method, path, fields); None closes nothing on GitHub.

    Returns:
        The plan delivered, with the archive call of each child session and the parent's own copy; or what it still
        waits for.

    Raises:
        ReviewError: no delegated plan, or a child neither merged nor forgotten.
    """
    ticket = port.ticket(sid)
    plan = crew.delegated(ticket)
    if plan is None:
        raise ReviewError("no delegated plan is in force in this session")
    team = ticket.get("crew") or {}
    running = waiting(ticket)
    if running:
        raise ReviewError(f"these children are neither merged nor forgotten: {', '.join(running)}; check and accept "
                          "each (accept merges it), or forget it")
    own = own_files(ticket)
    if own and ticket.get("phase") != "deliver":
        return (f"Every child is merged or forgotten. The plan waits for your own files ({', '.join(own)}): commit them "
                "with step_done, then run('orchestra', 'close', {}) again.")
    gaps = synced.missing(port, ticket) if folder else []
    if gaps:
        find = synced.find_words(port, sid, ticket, gaps)  # a child's folder no Drive answer showed yet: found first
        return "Every child is merged or forgotten. " + synced.ask_text(ticket, folder, gaps, find=find)
    sessions = [e["sid"] for e in team.values() if e.get("sid") and e.get("state") != crew.REMOVED
                and not lanes.is_lane(e["sid"])]  # a lane is no cloud session: its clone is removed (plan 195)
    lines = [f"Archive the child session {s} now, if it is not archived yet: {cloud.ARCHIVE} {json.dumps({'session_id': s})}"
             for s in sessions] + lanelife.finish(port, ticket)
    nothing = not any(team.get(c["name"], {}).get(MERGED) for c in plan["children"]) and not own_step_done(ticket)
    port.close_plan(sid, port.ticket(sid), "abandoned" if nothing else "delivered", lines)
    said = (f"Plan {plan['id']} ({ticket['draft']}) is closed with nothing delivered: no child was merged and no step of "
            "its own was done; it is kept as abandoned." if nothing else
            f"Plan {plan['id']} ({ticket['draft']}) is delivered: every child is merged or forgotten.")
    review = plannotes.review_call(ticket["draft"], tickets.number(ticket))  # a review at every close (plan 188)
    return "\n".join([said] + lines + tidy.closed(ticket, github, nothing) + [review]
                     + memory_calls(port, ticket)
                     + ["Delete the check-in if you set one (delete_trigger), and report to the user. GitHub deletes "
                        "each merged branch when the repository deletes head branches on merge."]
                     + ([own_copy(port, sid, folder, into)] if folder else []))


def own_step_done(ticket: Ticket) -> bool:
    """Whether the parent did any step of its own: it has own files and gave up fewer steps than it has (a plan with
    no steps listed has one step of its own).

    Args:
        ticket: the parent's ticket.

    Returns:
        True when at least one step of the parent's own was done.
    """
    steps = len(((ticket.get("plan") or {}).get("steps")) or []) or 1
    return bool(own_files(ticket)) and int(ticket.get("skips") or 0) < steps


def memory_calls(port: PlanStore, ticket: Ticket) -> list[str]:
    """The Drive download call of each child's copy in the store, and each kept as expected (utils/ledger/fetch.py): the
    hook joins the saved file into the memory when the model makes the call. The autopilot's close names the same.

    Args:
        port: the ledger port.
        ticket: the parent's ticket.

    Returns:
        The words for the model; [] when no child's copy is in the store.
    """
    team = ticket.get("crew") or {}
    items = [{"fileId": str(s["fileId"]), "child": c["name"], "title": str(s.get("title") or "")}
             for c in ticket["plan"].get("children", []) if (s := (team.get(c["name"]) or {}).get("stored"))
             and s.get("fileId")]
    if items and getattr(port, "path", None):
        fetch.expect(Path(port.path).parent, items)
    return fetch.calls(items)


def own_copy(port: PlanStore, sid: str, folder: str, into: str) -> str:
    """The parent's own plan-close copy, made at the close (utils/ledger/copies.py): it goes to the plan's folder of
    the project tree as parent-close-...; the model only uploads it.

    Args:
        port: the ledger port.
        sid: the parent's session.
        folder: the store's Drive folder.
        into: the session's working folder; "" or not a folder: the model exports by hand.

    Returns:
        The copy and its upload call; or the export to run when it could not be made here.
    """
    if into and os.path.isdir(into):
        try:
            return "Your own ledger is saved too, as the plan-close copy. " + copies.make(port, sid, "plan-close", into,
                                                                                        folder)
        except LedgerError as e:
            why = f" (it could not be made here: {e})"
    else:
        why = ""
    return (f"Save your own ledger too{why}: run('ledger', 'export', {{reason: 'plan-close'}}) and upload it (it goes "
            "to the plan's own folder of the project tree as parent-close-..., as its answer says).")


def ready_to_close(port: PlanStore, sid: str, folder: str) -> bool:
    """Whether close would deliver the delegated plan now: every child merged or forgotten, the parent's own files
    committed, and every child's copy in the store (or waived).

    Args:
        port: the ledger port.
        sid: the parent's session.
        folder: the store's Drive folder; "" when none is set.

    Returns:
        True when close delivers it.
    """
    ticket = port.ticket(sid) if sid else None
    plan = crew.delegated(ticket)
    if plan is None or not ticket:
        return False
    team = ticket.get("crew") or {}
    if any(not team.get(c["name"], {}).get(MERGED) and team.get(c["name"], {}).get("state") not in GONE
           for c in plan["children"]):
        return False
    if own_files(ticket) and ticket.get("phase") != "deliver":
        return False
    return not (synced.missing(port, ticket) if folder else [])


def close_when_done(port: PlanStore, sid: str, folder: str, into: str) -> list[str]:
    """The autopilot's close: when the hook has just seen a child's copy in the store and the plan is ready, close it
    (and make the plan-close copy) with no call of the model; else nothing.

    Args:
        port: the ledger port.
        sid: the parent's session.
        folder: the store's Drive folder.
        into: the session's working folder, where the plan-close copy is made.

    Returns:
        ["Autopilot: <the close>"] when it closed the plan; [] when it is not ready or close refused.
    """
    places.keep_working(port, sid, into)  # the hook saw the session's own folder: the plan-close copy is written there
    if not ready_to_close(port, sid, folder):
        return []
    from harness.utils.git.github import call  # the hook holds no github port: a forgotten child's issue needs it
    try:
        return ["Autopilot: " + close(port, sid, folder, into, call)]
    except ReviewError:
        return []
