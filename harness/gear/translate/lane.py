"""LaneCalls (plan 195): what a subagent never does, as rule actions (kind lane, what: the rule's place); the when rows of
gear/rules decide them.
- lane.cli: a subagent's shell line runs the harness's CLI (python3 <core>/anchor.py cli ...). The CLI cannot tell
  whose call it is (it would act as the parent's session); a subagent uses the harness's MCP tools, where the hook
  stamps a lane's caller (utils/orchestra/lanes.py)."""
from __future__ import annotations

from typing import Any, Optional

from harness.utils.contracts import RULE_ACTIONS, Event, Translator
from harness.utils.shapes import Facts


class LaneCalls(Translator):
    """The rule actions of a subagent's call before it runs: cli for a shell line that runs the harness's CLI."""
    READS = ("harness_cli",)
    VOCABULARY = ("kind", "what")

    def translate(self, event: Event, facts: Optional[Facts] = None) -> Facts:
        """A subagent's rule actions before a call runs; {} for the main agent's calls and any other call.

        Args:
            event: the hook call.
            facts: the facts read before (harness_cli: the shell line runs the harness's CLI).

        Returns:
            {RULE_ACTIONS: [{kind: lane, what: cli, detail}]} or {}.
        """
        facts = facts or {}
        if event.kind != "PreToolUse" or not event.agent or not facts.get("harness_cli"):
            return {}
        act: dict[str, Any] = {"kind": "lane", "what": "cli",
                               "detail": f"the subagent {event.agent} ran the harness's CLI"}
        return {RULE_ACTIONS: [act]}
