"""plan steps: step_done commits the current step of the session's plan (the harness checks it, then commits; the last
step delivers the plan), step_skip gives the current step up, test_add registers a test of a behaviour (the CLI's add
test door, for a caller that runs no CLI: a lane, plan 195), undo deletes files the session made outside its plan
(plan 199). git commit from the shell is refused."""
from __future__ import annotations

import os
from typing import Any

from harness.utils.contracts import ActionContext, ActionError, McpAction, READ, WRITE, session_of
from harness.utils.ledger.writes import wrote
from harness.utils.orchestra import child
from harness.utils.plan import grants, undo
from harness.utils.plan.closing import close_question
from harness.utils.plan.steps import step_done, step_skip

ACTIONS = [("plan.step_done", "StepDone"), ("plan.step_skip", "StepSkip"), ("plan.plan_close", "PlanClose"),
           ("plan.test_add", "TestAdd"), ("plan.undo", "Undo")]
class StepDone(McpAction):
    """plan.step_done: the harness checks the current step and commits it."""
    block, name, effect = "plan", "step_done", WRITE
    summary = ("End the current step: the harness checks what it owes (its behaviours' tests, a green verify of the "
               "current files, no secret, not a protected branch) and commits the step's files with this message")
    args_schema = {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}
    needs = ("plans", "session", "commit_judge", "git_judge")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """End the current step of the session's plan (utils/plan/steps.step_done): the harness checks and commits
        it, then pushes the plan's branch (plan 226); answer what was done and what comes next."""
        return step_done(ctx.ports["plans"], session_of(ctx), args["message"], ctx.ports["commit_judge"],
                         ctx.ports["git_judge"])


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
    """plan.undo: the harness deletes files the caller's session made outside its plan (plan 199)."""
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
