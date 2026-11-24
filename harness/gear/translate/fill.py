"""FillCalls: a fill tag that reached the gate, as a rule action (kind fill, op unknown); the when row fill.unknown
refuses it. The hook fills a tag it may fill before the gate judges the call (assemble/engine/build.run_hook puts the
kept call in its place, utils/forge/fill.py); so a tag the gate still sees is one that may not be filled (unknown,
used, kept for another tool or another session), and it never reaches a tool."""
from __future__ import annotations

from typing import Optional

from harness.utils.contracts import RULE_ACTIONS, Event, Translator
from harness.utils.forge import fill
from harness.utils.shapes import Facts


class FillCalls(Translator):
    """The rule action of a fill tag the hook could not fill."""
    VOCABULARY = ("kind", "op")

    def translate(self, event: Event, facts: Optional[Facts] = None) -> Facts:
        """Before a tool call that still holds a fill tag: fill.unknown with the tag; {} for every other call."""
        if event.kind != "PreToolUse":
            return {}
        codes = fill.codes_in(event.input)
        if not codes:
            return {}
        return {RULE_ACTIONS: [{"kind": "fill", "op": "unknown", "detail": fill.tag_of(codes[0])}]}
