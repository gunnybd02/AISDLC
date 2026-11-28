"""sessions: the registry of sessions (utils/sessions/registry.py), read. The hook keeps it from the platform's answers;
the harness never calls the platform itself, so the one call that refreshes it is named in the answer."""
from __future__ import annotations

import json
from typing import Any

from harness.utils.contracts import READ, ActionContext, McpAction
from harness.utils.sessions import registry

ACTIONS = [("sessions.list", "List")]
REFRESH = {"tool": "mcp__claude-code-remote__list_sessions", "arguments": {"children": True}}


class List(McpAction):
    """sessions.list: the registry's rows and the one list_sessions call that refreshes them."""
    block, name, effect = "sessions", "list", READ
    summary = ("The registry of sessions: one row per session the harness heard of (id, host, role, parent, plan, model, "
               "state, first and last seen, cost), and the one list_sessions call that refreshes it; writes nothing")
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The rows, one JSON object per line (none: say so), then the call to make; the hook records its answer."""
        rows = registry.listed(ctx.ports["ledger"])
        body = "\n".join(json.dumps(r, sort_keys=True) for r in rows) if rows else "(no session is registered yet)"
        return (f"{body}\nTo refresh: call {REFRESH['tool']} with {json.dumps(REFRESH['arguments'])}; the hook updates "
                "the rows from its answer.")
