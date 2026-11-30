"""lookback: the record read back in plain answers (plan 188, .claude/docs/lookback-design.md). Read actions only: no
form, no gate; each answer is short text and names where its facts came from (the ledger, the memory, the history of
the clone, GitHub). The one thing written is the expectation of a copy an answer names, as the close writes it, so the
hook joins that download into the memory.

- plan {plan | id}: one plan's story (utils/ledger/story.py)."""
from __future__ import annotations

from typing import Any

from harness.utils.contracts import READ, ActionContext, ActionError, McpAction
from harness.utils.ledger import story

ACTIONS = [("lookback.plan", "Plan")]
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
        if found:
            return story.tell(port.path, found)
        if desk:
            return f"Plan {desk} is in neither this ledger nor the memory: ask by its number to have its copy named."
        return story.missing(port, number)
