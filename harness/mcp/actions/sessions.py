"""sessions: the sessions block. list reads the registry (utils/sessions/registry.py); start, message, handover and close
answer the one platform call to make (utils/sessions/cloud.py, the cloud host). The harness never calls the platform
itself; the hook records each answer in the registry. rule keeps the user's standing rules (utils/sessions/rules.py),
and resume loads an old session's context from the store (utils/sessions/resume.py), both plan 212; after a
resume the hook names each next step of the load (utils/sessions/follow.py, plan 220)."""
from __future__ import annotations

import json
from typing import Any

from harness.utils.contracts import READ, WRITE, ActionContext, ActionError, McpAction, answered, session_of
from harness.utils.orchestra import crew
from harness.utils.sessions import cloud, follow, registry, resume, rules

ACTIONS = [("sessions.list", "List"), ("sessions.start", "Start"), ("sessions.message", "Message"),
           ("sessions.handover", "Handover"), ("sessions.close", "Close"), ("sessions.rule", "Rule"),
           ("sessions.resume", "Resume")]
REFRESH = {"tool": cloud.LIST, "arguments": {"children": True}}
SID = {"type": "string", "description": "the platform session id (session_...)"}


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


class Start(McpAction):
    """sessions.start: the create_session call for a new session."""
    block, name, effect = "sessions", "start", WRITE
    summary = ("Start a cloud session: the answer is the short create_session call to make (the harness keeps the whole "
               "brief); Sonnet by default, another model asks the user's Allow first; the hook records the session")
    args_schema = {"type": "object", "required": ["brief", "title"],
                   "properties": {"brief": {"type": "string"}, "title": {"type": "string"}, "model": {"type": "string"},
                                  "plan": {"type": "string", "description": "a plan number to tag the session with"}}}
    needs = ("ledger", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The short create_session call (cloud.start)."""
        return answered((cloud.CloudError,), lambda: cloud.start(
            ctx.ports["ledger"], session_of(ctx), args["brief"], args["title"], args.get("model", ""), args.get("plan", "")))


class Message(McpAction):
    """sessions.message: the send_message call to a session the registry knows."""
    block, name, effect = "sessions", "message", WRITE
    summary = "Message a session the registry knows: the answer is the send_message call to make; empty text is refused"
    args_schema = {"type": "object", "required": ["sid", "text"], "properties": {"sid": SID, "text": {"type": "string"}}}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The send_message call (cloud.message)."""
        return answered((cloud.CloudError,), lambda: cloud.message(registry.known(ctx.ports["ledger"], args["sid"]), args["sid"], args["text"]))


class Handover(McpAction):
    """sessions.handover: a session marked handed over, with why."""
    block, name, effect = "sessions", "handover", WRITE
    summary = "Hand a registered session over to the user, with why: the registry marks it; it stays, nothing is archived"
    args_schema = {"type": "object", "required": ["sid", "why"], "properties": {"sid": SID, "why": {"type": "string"}}}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Mark the session handed over (registry.handover)."""
        why = answered((ValueError,), lambda: registry.handover(ctx.ports["ledger"], args["sid"], args["why"]))
        return f"Session {args['sid']} is handed over ({why}); it stays open and nothing is archived."


class Close(McpAction):
    """sessions.close: the archive_session call."""
    block, name, effect = "sessions", "close", WRITE
    summary = ("Close a session: the answer is the archive_session call to make; a child of this session's delegated plan "
               "that still runs is refused")
    args_schema = {"type": "object", "required": ["sid"], "properties": {"sid": SID}}
    needs = ("plans", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The archive_session call (cloud.close)."""
        ticket = ctx.ports["plans"].ticket(session_of(ctx))
        team = (ticket or {}).get("crew") or {}
        running = {(team.get(n) or {}).get("sid"): n for n in (crew.running(ticket) if ticket else [])}
        return answered((cloud.CloudError,), lambda: cloud.close(running, args["sid"]))


class Rule(McpAction):
    """sessions.rule: keep or end one of the user's standing rules."""
    block, name, effect = "sessions", "rule", WRITE
    summary = ("Keep a standing rule the user gave for all later work, in the user's own words (text; turn: the turn it "
               "came from), or end one (drop: its id); sessions.resume gives every rule in force to a later session")
    args_schema = {"type": "object", "properties": {"text": {"type": "string"}, "turn": {"type": "integer"},
                                                    "drop": {"type": "string", "description": "a rule's id (r...)"}}}
    needs = ("ledger", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Keep the rule or end it (rules.keep, rules.drop), then the rules in force."""
        port, sid = ctx.ports["ledger"], session_of(ctx)
        if bool(str(args.get("text") or "").strip()) == bool(args.get("drop")):
            raise ActionError("give text (a rule to keep, in the user's words) or drop (a rule's id), one of them")
        if args.get("drop"):
            words = answered((ValueError,), lambda: rules.drop(port, sid, str(args["drop"])))
            head = f"Rule {args['drop']} is ended: {words}"
        else:
            rid, new = answered((ValueError,), lambda: rules.keep(port, sid, args["text"], int(args.get("turn") or 0)))
            head = f"Rule {rid} is kept." if new else f"Rule {rid} holds these words already: nothing is added."
        return "\n".join([head, "Rules in force:", *rules.lines(rules.in_force(port))])


class Resume(McpAction):
    """sessions.resume: load an old session's context from the store, one move at a time."""
    block, name, effect = "sessions", "resume", READ
    summary = ("When the user asks to load or continue an old session: the first Drive call of the load (the harness "
               "names each next one with its answer) or its brief: standing rules, last turns with my replies, open "
               "plan; name: its name in sessions.csv; sid: a session the ledger or memory holds; turns: 1-20; turn: one")
    args_schema = {"type": "object", "properties": {
        "name": {"type": "string", "description": "the session's name as the user says it (its row in sessions.csv)"},
        "sid": {"type": "string", "description": "a Claude Code session id; none for the newest other session"},
        "turns": {"type": "integer", "description": "how many of its last turns, 1 to 20 (10)"},
        "turn": {"type": "integer", "description": "one turn to give whole (with sid)"}}}
    needs = ("ledger", "session")

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """The next move or the brief (resume.answer); a load's want is kept for the hook (follow.started)."""
        port, sid, name = ctx.ports["ledger"], str(args.get("sid") or ""), str(args.get("name") or "")
        turns = int(args.get("turns") or resume.TURNS)
        kind, words = answered((ValueError,), lambda: resume.answer(port, sid, turns, int(args.get("turn") or 0), name))
        if not sid:  # a load from the store: the hook names its next steps for the session that called
            follow.started(port, str(ctx.ports["session"]() or ""), name, turns, kind, words)
        return words
