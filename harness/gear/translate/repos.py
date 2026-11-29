"""RepoCalls: a repository a session would attach to itself, as a rule action (kind repo, op attach, detail the
repository and its access); the when row repo.attach decides it. A session the user guides starts on AISDLC, where its
harness is installed, and works in another repository only after the user approved attaching that one (plan 169): the
user is asked each time. Listing repositories and every other call are free.

The attach is known by what it is, not by its server's name: an MCP tool whose last name part is add_repo (Claude Code
names a server by its name or by an id)."""
from __future__ import annotations

from typing import Any

from harness.utils.contracts import RULE_ACTIONS, Event, Translator
from harness.utils.shapes import Facts

ATTACH = "add_repo"
DEFAULT_ACCESS = "read"  # add_repo's own default


class RepoCalls(Translator):
    """The rule action of an add_repo call, before it runs."""
    VOCABULARY = ("kind", "op")

    def translate(self, event: Event) -> Facts:
        """One rule action for an add_repo call before it runs; else {}.

        Args:
            event: the hook call.

        Returns:
            {RULE_ACTIONS: [{"kind": "repo", "op": "attach", "detail": "owner/repo (access)"}]} for a PreToolUse of an
            MCP tool named add_repo; {} for any other call.
        """
        parts = str(event.tool or "").split("__")
        if event.kind != "PreToolUse" or len(parts) < 3 or parts[0] != "mcp" or parts[-1] != ATTACH:
            return {}
        given: dict[str, Any] = event.input if isinstance(event.input, dict) else {}
        name = f"{given.get('owner') or '?'}/{given.get('repo') or '?'}"
        access = str(given.get("access") or DEFAULT_ACCESS)
        return {RULE_ACTIONS: [{"kind": "repo", "op": "attach", "detail": f"{name} ({access})"}]}
