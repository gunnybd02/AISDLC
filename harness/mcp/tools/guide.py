"""guide: read a skill of the library, or the actions of a block with their arguments (one action with topic). A skill
read is recorded as a skill load of the calling session (docs/12-ledger.md)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from harness.mcp.actions.table import ActionTable, signature
from harness.mcp.server.tool import Result, Tool

if TYPE_CHECKING:
    from harness.mcp.skills.library import Skills


class Guide(Tool):
    """The guide tool: a skill's text, or the actions of a block."""
    name = "guide"
    description = "Read a skill (mode skills) or the actions of a block (mode mcp); topic narrows to one action."
    schema = {"type": "object", "properties": {"name": {"type": "string"}, "mode": {"type": "string", "enum": ["skills", "mcp"]},
                                               "topic": {"type": "string"}}, "required": ["name", "mode"]}

    def __init__(self, skills: Skills, table: ActionTable, ports: Optional[dict[str, Any]] = None) -> None:
        """Keep the library and the action table it reads, and the server's ports.

        Args:
            skills: the library of skills.
            table: the action table.
            ports: the server's ports by name; plans (the ledger port) and session record a skill load. None: a
                guide that records nothing.
        """
        self.skills, self.table, self.ports = skills, table, ports or {}

    def call(self, args: dict[str, Any]) -> Result:
        """Answer {name, mode, topic?}: the whole text of a skill (mode skills), or the block's actions, one line
        each with its signature, summary and effect (mode mcp; topic keeps one action); an error for an unknown
        mode, skill, block or action."""
        name, mode, topic = args.get("name"), args.get("mode"), args.get("topic")
        if mode == "skills":
            skill = self.skills.get(name)
            if not skill:
                return Result(f"No skill {name}; code(search='words') lists them.", True)
            ledger = self.ports.get("plans")
            if hasattr(ledger, "skill_load"):  # the load is recorded for the session, with its epoch
                ledger.skill_load(self.ports.get("session"), skill.name, "guide")
            return Result(skill.text)
        if mode != "mcp":
            return Result("mode is skills or mcp", True)
        if name not in self.table.blocks:
            return Result(f"No block {name}; code(search='words') lists them.", True)
        actions = self.table.actions(name)
        if topic:
            actions = [a for a in actions if a.name == topic]
            if not actions:
                return Result(f"Block {name} has no action {topic}.", True)
        lines = [f"Block {name}: actions (call {name}_read.<action>(...) or {name}_write.<action>(...) with the code tool):"]
        return Result("\n".join(lines + [f"  {signature(a)} - {a.summary} [{a.effect}]" for a in actions]))
