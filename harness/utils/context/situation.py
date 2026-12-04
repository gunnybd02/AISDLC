"""now: where an agent stands and what it does next, in a few lines. facts() gathers them (the repository and its
branch, its map from the context folder, the session's plan in force: its open step, the files it may change, the
behaviours it owes, the last verify, files changed since a green one); lines() writes them and the next calls, so an
agent needs no whole skill to know its next move."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from harness.utils.context import checkpoints
from harness.utils.git.branches import current
from harness.utils.git.facts import head
from harness.utils.git.github import repo_key
from harness.utils.git.run import GitError, git
from harness.utils.plan import tickets
from harness.utils.plan.steps import step_behaviors
from harness.utils.plan.stop import unverified
from harness.utils.shapes import PlanStore, Ticket

MODULES = 8  # the most module names on the map line


def plan_facts(port: PlanStore, ticket: Ticket) -> dict[str, Any]:
    """The plan in force under an open ticket: number, title, phase, open step, its files, owed behaviours (with
    whether each test file exists), the last verify (None: never; True: green; False: red) and the changed files no
    green verify saw."""
    plan = ticket["plan"] or {}
    steps, n = tickets.steps_of(plan), int(ticket.get("step") or 0)
    step = steps[n] if n < len(steps) else {}
    root = str(plan.get("root") or "")
    owed = [(b["id"], bool(b.get("test")) and os.path.exists(os.path.join(root, b["test"])))
            for b in step_behaviors(plan, n)]
    receipt = port.receipt(plan)
    return {"number": tickets.number(ticket), "title": plan.get("title") or "", "phase": ticket.get("phase"),
            "step": n, "steps": len(steps), "commit": step.get("commit") or "",
            "files": list(step.get("files") or []) + list(step.get("tests") or []), "owed": owed,
            "verified": None if receipt is None else bool(receipt["ok"]), "changed": unverified(port, plan)}


def facts(port: PlanStore, ticket: Optional[Ticket], url: str, clone: str, rmap: Optional[dict[str, Any]],
          problem: str) -> dict[str, Any]:
    """Everything now says: the repository (URL, clone, branch, head), its map or why there is none, and the plan.

    Args:
        port: the ledger port (receipts).
        ticket: the session's ticket, or None.
        url: the repository's URL ("" when it has no origin).
        clone: its folder on this machine ("" for none).
        rmap: its map (utils/context/semantic.repo_map), or None.
        problem: why there is no map ("" with one).

    Returns:
        {url, clone, branch, head, map, problem, plan}; plan is None with no open ticket in execute or deliver.
    """
    open_plan = ticket and ticket.get("state") == "open" and ticket.get("plan") \
        and ticket.get("phase") in (tickets.EXECUTE, tickets.DELIVER)
    branch = current(clone) if clone else ""
    return {"url": url, "clone": clone, "branch": branch,
            "head": (head(clone) or "")[:12] if clone else "", "map": rmap, "problem": problem,
            "checkpoint": checkpoint(rmap, url, clone, branch),
            "plan": plan_facts(port, ticket) if open_plan else None}


def checkpoint(rmap: Optional[dict[str, Any]], url: str, clone: str, branch: str) -> Optional[dict[str, Any]]:
    """The map's last sync of this repository: {commit (12 characters), ahead (commits of HEAD after it, None when the
    clone does not know the commit)}; None with no map, no clone or no sync yet."""
    if not rmap or not clone:
        return None
    row = checkpoints.last(Path(rmap["folder"]) / checkpoints.FILE, repo_key(url) or url, branch or "")
    if not row or not row.get("commit"):
        return None
    try:
        ahead: Optional[int] = int(str(git(clone, "rev-list", "--count", f"{row['commit']}..HEAD")).strip())
    except (GitError, ValueError):
        ahead = None
    return {"commit": row["commit"][:12], "ahead": ahead}


def next_calls(f: dict[str, Any]) -> list[str]:
    """The next one to three moves, in order."""
    plan, out = f["plan"], []
    if plan is None:
        out.append('present a plan: run("plan", "plan_present", {"plan": {...}}) (guide("work", "skills"), part 2)')
    elif plan["phase"] == tickets.DELIVER:
        out += ["open the pull request into the plan's base and wait for its CI",
                'run("plan", "merge", {"pr": <its number>})']
    else:
        missing = [i for i, written in plan["owed"] if not written]
        if missing:
            out.append("write the test of " + ", ".join(missing))
        if missing or plan["verified"] is not True or plan["changed"]:
            out.append('run("verify", "run", {}) and fix what is red')
        out.append('run("plan", "step_done", {"message": "<what the step did>"})')
    if f["map"] is None:
        out.append('no map of this repository: run("context", "map", {"path": "<the context folder>"}) drafts one')
    return out


def lines(f: dict[str, Any]) -> list[str]:
    """The lines of now: the repository, its map, the plan, then Next."""
    rmap = f["map"]
    out = [f"{rmap['name'] if rmap else 'Repository'}: {f['url'] or 'no origin'}, branch {f['branch'] or '-'} at "
           f"{f['head'] or '-'} ({f['clone'] or 'no clone here'})"]
    if rmap:
        names = list((rmap["map"].get("modules") or {}))
        more = f" (+{len(names) - MODULES} more)" if len(names) > MODULES else ""
        out.append(f"Map: {rmap['file']}, {len(names)} modules: {', '.join(names[:MODULES])}{more}")
        mark = f.get("checkpoint")
        if mark:
            ahead = "unknown commits" if mark["ahead"] is None else f"{mark['ahead']} commit(s)"
            out.append(f"Checkpoint: {mark['commit']}, the branch is {ahead} ahead of it")
    else:
        out.append(f"Map: none ({f['problem']})")
    plan = f["plan"]
    if plan is None:
        out.append("Plan: none in force in this session.")
    elif plan["phase"] == tickets.DELIVER:
        out.append(f"Plan {plan['number']}: {plan['title']}; all {plan['steps']} steps done, in Deliver.")
    else:
        verify = {None: "never", True: "green", False: "RED"}[plan["verified"]]
        out += [f"Plan {plan['number']}: {plan['title']}; step {plan['step'] + 1} of {plan['steps']}: {plan['commit']}",
                f"May change: {', '.join(plan['files']) or 'the plan files'}",
                "Owes: " + (", ".join(f"{i} (test {'written' if w else 'missing'})" for i, w in plan["owed"])
                            or "no behaviour"),
                f"Last verify: {verify}" + (f"; changed since a green one: {', '.join(plan['changed'])}"
                                            if plan["changed"] else "")]
    return out + ["Next: " + "; then ".join(next_calls(f))]
