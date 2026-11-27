"""Child cost: a child's whole session as the platform records it (get_session or archive_session of the cloud server).

The answer of either tool for a child's session holds the session's tokens by type and its cost_usd. The harness keeps
one record per child session (pl_notes kind child.cost, target "plan/name", key the session id, text JSON
{tokens: {model: {type: n}}, cost_usd}). A newer answer of the same session is a new row (the ledger only grows) and
the newest row of each session is that session's record. A child's record is the sum of its sessions' records: a child
restarted in a second session keeps one record per session, and its cost is all of them. A record kept under the key
"cost" (before sessions were keyed) counts only while the child has no session-keyed record.
A session that is no child's, or an answer with no usage, keeps nothing.
Only numbers and the model id are read from the answer (which may sit inside other text); none of its words are kept.
costs.report takes this record first, and the child's USD on the cost page is its cost_usd."""
from __future__ import annotations

import json
import re
import time
from typing import Any, Optional

from harness.utils.ledger.store import note
from harness.utils.orchestra import doorbell

KIND = "child.cost"
LEGACY = "cost"  # the key of a record kept before records were keyed by session
TOOLS = ("__get_session", "__archive_session")
KINDS = {"input_tokens": "input", "output_tokens": "output", "cache_creation_input_tokens": "cache_write",
         "cache_read_input_tokens": "cache_read", "input": "input", "output": "output", "cache_write": "cache_write",
         "cache_read": "cache_read", "cache_creation": "cache_write", "cache_read_tokens": "cache_read",
         "cache_write_tokens": "cache_write"}
SESSION = re.compile(r"^session_[0-9A-Za-z]{8,}$")
MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\[\]-]{0,63}$")


def is_call(tool: Any) -> bool:
    """Whether a tool name is the cloud server's get_session or archive_session."""
    name = str(tool or "")
    return name.startswith("mcp__") and name.endswith(TOOLS)


def number(value: Any) -> Optional[float]:
    """A JSON number (not a bool, not negative), else None."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None


def objects(text: str) -> list[Any]:
    """Every JSON object or array that starts in the text (the answer may sit inside other words)."""
    found, decoder, i = [], json.JSONDecoder(), 0
    while True:
        i = min([p for p in (text.find("{", i), text.find("[", i)) if p >= 0], default=-1)
        if i < 0:
            return found
        try:
            value, end = decoder.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        found.append(value)
        i = end


def walk(value: Any) -> list[dict[str, Any]]:
    """Every dict inside a value, outer first."""
    if isinstance(value, dict):
        return [value] + [d for v in value.values() for d in walk(v)]
    if isinstance(value, list):
        return [d for v in value for d in walk(v)]
    return []


def read(response: Any) -> list[dict[str, Any]]:
    """The records an answer holds: [{sid, model, tokens: {type: n}, cost_usd}], numbers and the model id only.

    The platform's answer is {id, configured_model, session_context: {model}, external_metadata: {last_served_model,
    usage: {input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd}}}, maybe inside other text."""
    # The answer as it is (a dict, a list of MCP text blocks) plus the JSON found in each of its texts (doorbell.words
    # reads every text of the answer, however nested); childcost keeps none of those texts, only what it reads from them.
    tops = [] if isinstance(response, str) else [response]
    tops += [top for text in doorbell.words(response) for top in objects(text)]
    out = []
    for top in tops:
        for d in walk(top):
            meta = d.get("external_metadata") if isinstance(d.get("external_metadata"), dict) else d
            usage = meta.get("usage")
            if not isinstance(usage, dict):
                continue
            tokens = {KINDS[k]: int(n) for k, v in usage.items() if k in KINDS and (n := number(v)) and n > 0}
            cost = number(usage.get("cost_usd"))
            if cost is None:
                cost = number(d.get("cost_usd"))
            if not tokens and not cost:
                continue
            sid = next((v for v in (d.get("session_id"), d.get("id")) if isinstance(v, str) and SESSION.match(v)), "")
            context = d.get("session_context") if isinstance(d.get("session_context"), dict) else {}
            model = next((v for v in (meta.get("last_served_model"), d.get("configured_model"), context.get("model"),
                                      d.get("model"), usage.get("model")) if isinstance(v, str) and MODEL.match(v)), "")
            out.append({"sid": sid, "model": model, "tokens": tokens, "cost_usd": cost or 0.0})
    return out


def owner(port: Any, sid: str) -> Optional[str]:
    """The "plan/name" of the child that runs in a session; None when the session is no child's."""
    if not sid:
        return None
    for r in port.rows("SELECT plan_id, name FROM pl_children WHERE sid = ? ORDER BY at DESC, rowid DESC LIMIT 1", (sid,)):
        return f"{int(r['plan_id'])}/{r['name']}"
    return None


def keep(port: Any, event: Any) -> list[str]:
    """After a get_session or archive_session of a child's session: keep its record as a new row keyed by the session.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of any tool.

    Returns:
        [] always: the record is written, nothing is told.
    """
    if event.kind != "PostToolUse" or not is_call(event.tool):
        return []
    asked = str((event.input if isinstance(event.input, dict) else {}).get("session_id") or "")
    for rec in read(event.response):
        sid = asked or rec["sid"]
        target = owner(port, sid)
        if target is None or (asked and rec["sid"] and rec["sid"] != asked):
            continue
        body = {"tokens": {rec["model"]: rec["tokens"]} if rec["tokens"] else {}, "cost_usd": rec["cost_usd"]}
        at = int(time.time() * 1000)

        def write(con: Any, _rec: Any, target: str = target, sid: str = sid, body: dict = body, at: int = at) -> None:
            note(con, KIND, target, sid, json.dumps(body, sort_keys=True), None, at)
        port.write(write)
        break
    return []


def record(port: Any, plan: Any, child: str) -> Optional[dict[str, Any]]:
    """A child's kept record: {tokens, toolCalls, cost_usd}, the sum over its sessions of each session's newest record
    (tokens by model and type, cost_usd); a legacy record under the key "cost" only while no session has one. None when
    none is kept."""
    by_session: dict[str, str] = {}
    legacy: list[str] = []
    for r in port.rows("SELECT key, text FROM pl_notes WHERE kind = ? AND target = ? ORDER BY at DESC, rowid DESC",
                       (KIND, f"{plan}/{child}")):
        if r["key"] == LEGACY:
            legacy.append(r["text"])
        else:
            by_session.setdefault(r["key"], r["text"])  # the newest row of the session comes first
    tokens: dict[str, dict[str, int]] = {}
    cost, found = 0.0, False
    for text in list(by_session.values()) or legacy[:1]:
        try:
            body = json.loads(text)
        except (ValueError, TypeError):
            continue
        usd = number(body.get("cost_usd")) if isinstance(body, dict) else None
        if usd is None:
            continue
        found, cost = True, cost + usd
        for model, kinds in (body.get("tokens") or {}).items() if isinstance(body.get("tokens"), dict) else []:
            if not isinstance(kinds, dict):
                continue
            mine = tokens.setdefault(str(model), {})
            for kind, n in kinds.items():
                if number(n) is not None:
                    mine[str(kind)] = mine.get(str(kind), 0) + int(n)
    return {"tokens": tokens, "toolCalls": 0, "cost_usd": cost} if found else None
