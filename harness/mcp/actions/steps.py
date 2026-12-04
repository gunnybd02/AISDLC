"""plan steps: step_done commits the current step of the session's plan (the harness checks it, then commits; the last
step delivers the plan), step_skip gives the current step up, test_add registers a test of a behaviour (the CLI's add
test door, for a caller that runs no CLI: a lane), undo deletes files the session made outside its plan
. git commit from the shell is refused."""
from __future__ import annotations

import os
from typing import Any

from harness.utils.contracts import ActionContext, ActionError, McpAction, READ, WRITE, session_of
from harness.utils.context import semantic, sync
from harness.utils.git.facts import top
from harness.utils.git.run import GitError
from harness.utils.ledger.writes import wrote
from harness.utils.orchestra import child
from harness.utils.plan import grants, home, undo
from harness.utils.plan.closing import close_question
from harness.utils.plan.steps import StepError, in_force, step_behaviors, step_done, step_skip

ACTIONS = [("plan.step_done", "StepDone"), ("plan.step_skip", "StepSkip"), ("plan.plan_close", "PlanClose"),
           ("plan.test_add", "TestAdd"), ("plan.undo", "Undo")]


def step_owed(port: Any, sid: str) -> tuple[list[dict[str, Any]], str]:
    """(the open step's behaviours as {id, what, why, tests}, the plan's root) read before the step ends; ([], "") when
    no step is open (step_done then says why itself)."""
    try:
        ticket, plan = in_force(port, sid)
    except StepError:
        return [], ""
    registry = port.registry(plan)
    given = [{"id": b["id"], "what": b.get("what") or b["id"], "why": b.get("why") or "",
              "tests": list(registry.get(b["id"], {}).get("tests") or ([b["test"]] if b.get("test") else []))}
             for b in step_behaviors(plan, int(ticket.get("step") or 0))]
    return given, str(plan["root"])


def map_sync_line(root: str, given: list[dict[str, Any]], sid: str) -> str:
    """Sync the repository's map (the HARNESS_CONTEXT folder) at the step's commit with the step's behaviours.

    Args:
        root: the plan's root, in the repository.
        given: the step's behaviours ({id, what, why, tests}).
        sid: the session, named in the checkpoint row.

    Returns:
        "" with no context folder or no map of the repository (step_done answers as before); else one line saying what
        was synced, or one line why it could not be (the step stays done).
    """
    url, clone = home.origin_of(root), top(root)
    if not clone:
        return ""
    try:
        rmap = semantic.repo_map("", url)
    except semantic.ContextError:
        return ""
    try:
        done = sync.sync(rmap, clone, url, f"step_done {sid[:12]}", given, "HEAD")
    except (semantic.ContextError, GitError, OSError, ValueError) as e:
        return f"Map sync failed (the step stays done): {str(e).splitlines()[0][:200] if str(e) else repr(e)}"
    return (f"Map synced at {done['commit'][:12]} ({len(done['ac'])} rules drafted, {len(done['added'])} features "
            f"added, {done['files']} files read).")


class StepDone(McpAction):
    """plan.step_done: the harness checks the current step and commits it."""
    block, name, effect = "plan", "step_done", WRITE
    summary = ("End the current step: the harness checks what it owes (its behaviours' tests, a green verify of the "
               "current files, no secret, not a protected branch) and commits the step's files with this message")
    args_schema = {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}
    needs = ("plans", "session", "commit_judge", "git_judge")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """End the current step of the session's plan (utils/plan/steps.step_done): the harness checks and commits
        it, then pushes the plan's branch; answer what was done and what comes next."""
        port, sid = ctx.ports["plans"], session_of(ctx)
        given, root = step_owed(port, sid)
        said = step_done(port, sid, args["message"], ctx.ports["commit_judge"], ctx.ports["git_judge"])
        line = map_sync_line(root, given, sid) if root else ""
        return f"{said}\n{line}" if line else said


class StepSkip(McpAction):
    """plan.step_skip: the current step given up, its behaviours kept as skipped."""
    block, name, effect = "plan", "step_skip", WRITE
    summary = "Give the current step up with a reason (one line); its behaviours are kept as skipped"
    args_schema = {"type": "object", "properties": {"why": {"type": "string"}}, "required": ["why"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Give the current step up with why (utils/plan/steps.step_skip); answer the step that follows."""
        return step_skip(ctx.ports["plans"], session_of(ctx), args["why"])


class PlanClose(McpAction):
    """plan.plan_close: the close form of the session's plan."""
    block, name, effect = "plan", "plan_close", READ  # it only gives the question; the user's answer closes
    summary = ("Close the session's plan: the harness builds the account from the ledger (commits, files vs plan, "
               "verify, skipped) and gives the form; the user closes it (delivered, abandoned) or keeps it open")
    args_schema = {"type": "object", "properties": {"summary": {"type": "string"}, "exceptions": {"type": "array"}},
                   "required": []}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Answer the close form of the session's plan with the facts of the ledger (utils/plan/closing). ActionError
        in a child session: nobody could answer the form."""
        sid = session_of(ctx)
        refused = child.refusal(ctx.ports["plans"].ticket(sid), "never closes its plan")
        if refused:
            raise ActionError(refused)
        return close_question(ctx.ports["plans"], sid, args.get("summary"), args.get("exceptions"))


class TestAdd(McpAction):
    """plan.test_add: a test file registered for a behaviour of the caller's plan."""
    block, name, effect = "plan", "test_add", WRITE
    summary = ("Register a test file for a behaviour of the plan in force (the CLI's add test door, as an action): a "
               "lane registers each AC's test this way, as it runs no CLI")
    args_schema = {"type": "object", "properties": {
        "file": {"type": "string", "description": "the test file, from the plan's root or absolute; #name for one test"},
        "behavior": {"type": "string", "description": "the behaviour id, e.g. an AC's p195.thanks.ac1"},
        "what": {"type": "string", "description": "what the test proves, starting AC<n>: for an AC"}},
        "required": ["file", "behavior", "what"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Register the test (utils/plan/grants.add_test) for the caller's plan. ActionError for no plan in force, a
        bad path, behaviour id or what, or a file outside a child's card."""
        sid, port = session_of(ctx), ctx.ports["plans"]
        plan = port.approved(sid)
        if plan is None:
            raise ActionError("no approved plan is in force for this caller: take your card first")
        path = str(args["file"])
        path = path if os.path.isabs(path.partition("#")[0]) else os.path.join(plan["root"], path)
        try:
            return grants.add_test(port, sid, plan, path, args["behavior"], args["what"])
        except grants.DoorError as e:
            raise ActionError(str(e)) from e


class Undo(McpAction):
    """plan.undo: the harness deletes files the caller's session made outside its plan."""
    block, name, effect = "plan", "undo", WRITE
    summary = ("Delete files this session made outside its plan, as plan.outside_after and stop.outside ask: each must "
               "be one the repository does not track and the plan does not name, holding content this session wrote")
    args_schema = {"type": "object", "properties": {
        "files": {"type": "array", "items": {"type": "string"},
                  "description": "the files, from the plan's root or absolute"}}, "required": ["files"]}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Delete the files (utils/plan/undo.py) and record each delete as the session's write. ActionError for no
        plan in force or any path refused (then nothing is deleted)."""
        sid, port = session_of(ctx), ctx.ports["plans"]
        plan = port.approved(sid)
        if plan is None:
            raise ActionError("no approved plan is in force for this caller")
        try:
            done = undo.undo(plan, port.written(sid), [str(f) for f in args.get("files") or []])
        except undo.UndoError as e:
            raise ActionError(str(e)) from e
        port.write(lambda con, rec: [wrote(con, sid, full) for full in done])
        return f"Deleted {len(done)} file(s) this session made outside plan {plan['plan_id']}: {', '.join(done)}."
