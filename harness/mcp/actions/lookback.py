"""lookback: the record read back in plain answers (plan 188, .claude/docs/lookback-design.md). Read actions only: no
form, no gate; each answer is short text and names where its facts came from (the ledger, the memory, the history of
the clone, GitHub). The one thing written is the expectation of a copy an answer names, as the close writes it, so the
hook joins that download into the memory.

- plan {plan | id}: one plan's story (utils/ledger/story.py).
- trace {sha | path, line, repo?}: a commit, or the commit of a file's line, led to its plan (utils/ledger/trace.py).
- notes {plan | id}: a plan's notes by kind and its reviews (utils/ledger/plannotes.py).
- cost {plan | id}: a plan's cost at list prices, parent and children (utils/ledger/plancost.py)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from harness.utils.contracts import READ, ActionContext, ActionError, McpAction
from harness.utils.git.github import repo_of
from harness.utils.ledger import plancost, plannotes, story, trace
from harness.utils.plan import home

ACTIONS = [("lookback.plan", "Plan"), ("lookback.trace", "Trace"), ("lookback.notes", "Notes"),
           ("lookback.cost", "Cost")]
PLAN = {"type": "integer", "description": "a plan number (as its store folder P<n>- and branches name it)"}
DESK = {"type": "string", "description": "a desk id, pd-<time>-<6 hex>: one plan of any session"}


def which(args: dict[str, Any]) -> tuple[int, str]:
    """The plan an action names: (number, desk id); ActionError when it names neither."""
    desk, plan = str(args.get("id") or "").strip(), args.get("plan")
    if not desk and not isinstance(plan, int):
        raise ActionError("name the plan: {plan: <number>} or {id: 'pd-...'}")
    return (int(plan) if isinstance(plan, int) else 0), desk


class Plan(McpAction):
    """lookback.plan: one plan's story from the ledger and the memory."""
    block, name, effect = "lookback", "plan", READ
    summary = ("One plan's story, by number or desk id, from the ledger and the memory: revisions, approvals, steps, "
               "commits, verifies, behaviours, children, merges, the close, refusals; a missing plan names its copy")
    args_schema = {"type": "object", "properties": {"plan": PLAN, "id": DESK}, "required": []}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The story of the plan named, or how to find its copy."""
        number, desk = which(args)
        port = ctx.ports["ledger"]
        found = story.find(port.path, plan=number or None, desk=desk)
        if found:  # by number, also another session's plan of it in the store (plan 192)
            return "\n".join([story.tell(port.path, found)] + (story.others(port, number) if number else []))
        if desk:
            return f"Plan {desk} is in neither this ledger nor the memory: ask by its number to have its copy named."
        return story.missing(port, number)


class Notes(McpAction):
    """lookback.notes: a plan's notes and reviews."""
    block, name, effect = "lookback", "notes", READ
    summary = ("What a plan's record kept besides its proof: its notes by kind (merges, orders, child comments, costs, "
               "CI, tests, copies) and its reviews; with no review, the ledger.annotate call that writes one")
    args_schema = {"type": "object", "properties": {"plan": PLAN, "id": DESK}, "required": []}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The notes and reviews of the plan named, or how to find its copy."""
        number, desk = which(args)
        port = ctx.ports["ledger"]
        found = story.find(port.path, plan=number or None, desk=desk)
        if found:
            return plannotes.notes(port.path, found)
        return story.missing(port, number) if number else f"Plan {desk} is in neither this ledger nor the memory."


class Cost(McpAction):
    """lookback.cost: a plan's cost at list prices."""
    block, name, effect = "lookback", "cost", READ
    summary = ("What a plan cost at list prices: its own session's tokens by type and USD, each child's USD (the "
               "platform's record first), and the sum, with the cost page's numbers")
    args_schema = {"type": "object", "properties": {"plan": PLAN, "id": DESK}, "required": []}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The cost of the plan named, or how to find its copy."""
        number, desk = which(args)
        port = ctx.ports["ledger"]
        found = story.find(port.path, plan=number or None, desk=desk)
        if found:
            return plancost.cost(found[0])
        return story.missing(port, number) if number else f"Plan {desk} is in neither this ledger nor the memory."


def clone_for(ledger: str | Path, repo: str) -> str:
    """The clone a trace reads: a folder named as it is, a repository URL's clone (found by URL), else the harness
    home's own clone (the folder that holds the ledger's .claude). ActionError when a URL has no clone here."""
    if repo and Path(repo).is_dir():
        return repo
    if repo:
        found = home.clone_of(repo)
        if not found:
            raise ActionError(f"no clone of {repo} is here: attach it (add_repo) and clone it, then trace again")
        return found
    return str(Path(ledger).resolve().parents[2])


class Trace(McpAction):
    """lookback.trace: a commit, or the commit of a file's line, led to its plan."""
    block, name, effect = "lookback", "trace", READ
    summary = ("Why a piece of code is here: a commit (sha) or a file's line (path, line) led to its plan, through the "
               "ledger, the memory, the merge that brought it into main and the child's issue; repo: a URL or folder")
    args_schema = {"type": "object", "properties": {
        "sha": {"type": "string"}, "path": {"type": "string"}, "line": {"type": "integer"},
        "repo": {"type": "string", "description": "the repository's URL or its clone's folder; the harness by default"}},
        "required": []}
    needs = ("ledger", "github")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The plan of the commit named, and the link that found it."""
        sha, path, line = str(args.get("sha") or "").strip(), str(args.get("path") or "").strip(), args.get("line")
        if not sha and not (path and isinstance(line, int) and line > 0):
            raise ActionError("name the commit: {sha} or {path, line}")
        ledger = ctx.ports["ledger"].path
        clone = clone_for(ledger, str(args.get("repo") or "").strip())
        origin = home.origin_of(clone)
        return trace.trace(ledger, clone, sha=sha, path=path, line=line if path else 0, github=ctx.ports["github"],
                           slug=repo_of(origin) if origin else "")
