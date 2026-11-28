"""RequestCalls: a request action in a turn another session caused, as a rule action (kind request, op from_peer); the
when row request.from_peer refuses it (docs/sessions-design.md, the request rule on a turn's origin).

A request action asks for something new: a session opened (sessions.start, a create_session the harness did not keep),
a session told or archived that is no child of this session's plan (sessions.message, sessions.close, send_message,
archive_session), a child released, a handover, a secret expected. Only the user decides those, so in a turn whose
origin holds peer or trigger (utils/ledger/origin.py: an origin that cannot be read counts as peer) they are refused.
Work the approved plan covers stays allowed in any turn: spawn and the create_session call it kept, check, accept,
orders to and the archive of the plan's own children.

The port gives three facts: turn_origins (() -> the origin words of the session's newest turn), kept_call (tool,
input -> whether the harness kept that call for this session: utils/forge/fill.py) and plan_children (() -> the
session ids of the children of this session's plan)."""
from __future__ import annotations

from typing import Any, Optional

from harness.utils.contracts import RULE_ACTIONS, WRITE, Event, Translator
from harness.utils.forge import sessions
from harness.utils.shapes import Facts

RUN = "mcp__harness__run"
ALWAYS = ("sessions.start", "sessions.handover", "orchestra.release", "secret.expect")  # asked of the user, whoever
TO_CHILD = {"sessions.message": "sid", "sessions.close": "sid"}  # actions that name a session: its argument
CALLS = {"send_message": "session_id", "archive_session": "session_id"}  # platform tools that name a session
FROM = ("peer", "trigger")  # the origins a request is refused from


def tail(tool: Any) -> str:
    """The name of an MCP tool without its server (mcp__<server>__send_message is send_message); "" for another tool."""
    name = str(tool or "")
    return name.rsplit("__", 1)[-1] if name.startswith("mcp__") else ""


def request_of(event: Event, facts: Facts) -> str:
    """The request action a call is, or "".

    Args:
        event: the call before it runs.
        facts: the port's facts (kept_call, plan_children).

    Returns:
        The action or tool name; "" for a call that asks nothing new or is covered by the plan.
    """
    given = event.input if isinstance(event.input, dict) else {}
    children = facts.get("plan_children")
    mine = children() if callable(children) else set()
    if event.tool == RUN:
        if given.get("effect") != WRITE:
            return ""
        name = f"{given.get('block')}.{given.get('action')}"
        args = given.get("args") if isinstance(given.get("args"), dict) else {}
        if name in ALWAYS:
            return name
        return name if name in TO_CHILD and args.get(TO_CHILD[name]) not in mine else ""
    if sessions.is_call(event.tool):
        kept = facts.get("kept_call")
        return "create_session" if not (callable(kept) and kept(event.tool, given)) else ""
    name = tail(event.tool)
    if name in CALLS and given.get(CALLS[name]) not in mine:
        return name
    return ""


class RequestCalls(Translator):
    """The rule action of a request made in a turn another session caused."""
    VOCABULARY = ("kind", "op")
    READS = ("turn_origins", "kept_call", "plan_children")

    def translate(self, event: Event, facts: Optional[Facts] = None) -> Facts:
        """Before a call: from_peer when it is a request action and the turn's origin holds peer or trigger; {} for
        every other call, every other origin and a call the plan covers."""
        if event.kind != "PreToolUse":
            return {}
        facts = facts or {}
        asked = request_of(event, facts)
        origins = facts.get("turn_origins")
        if not asked or not callable(origins):
            return {}
        found = [o for o in origins() if o in FROM]
        if not found:
            return {}
        return {RULE_ACTIONS: [{"kind": "request", "op": "from_peer", "detail": f"{asked} in a {found[0]} turn"}]}
