"""verify: run the unit's tests for an approved plan; a commit needs a passing verify. Through this door the run goes
on in a process of its own (utils/plan/verifybg.py), so a long suite never holds the server past its 60 seconds."""
from __future__ import annotations

from typing import Any

from harness.utils.contracts import WRITE, ActionContext, ActionError, McpAction, session_of
from harness.utils.plan import verifybg

ACTIONS = [("verify.run", "Run")]


class Run(McpAction):
    """verify.run: the unit's tests for an approved plan, with a receipt kept."""
    block, name, effect = "verify", "run", WRITE
    summary = ("Run the test command in the plan's root and keep the receipt; a commit needs a passing verify. A long "
               "run goes on in its own process: call again until it answers passed or failed")
    args_schema = {"type": "object", "properties": {"plan": {"type": "string"}, "full": {"type": "boolean"}},
                   "required": ["plan"]}
    needs = ("plans", "verify_command", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Run the plan's verify command in a process of its own (utils/plan/verifybg.answer), which keeps the
        receipt; answer the result when it ends within the wait, else that it runs. full runs every test module.
        ActionError when there is no such plan, or it is not the calling session's plan in force."""
        try:
            return verifybg.answer(ctx.ports["plans"], args["plan"], session_of(ctx), bool(args.get("full")),
                                   list(ctx.ports["verify_command"]()))
        except ValueError as e:
            raise ActionError(str(e)) from e
