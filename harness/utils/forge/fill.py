"""Fill: a tool call the harness makes for the model, kept whole in the ledger, so the model never copies its long words
(a child's brief, a file reference, folder ids). The model sends the short call the harness answered, with one fill tag
(harness-fill:<12 hex>) as a value; the hook finds the tag, judges the kept call instead and answers Claude Code with
it as updatedInput (assemble/engine/build.run_hook, hooks/io.with_input). A tag is for one tool and one session, and
is used once: a tag that is not kept, used, sent to another tool or by another session is refused (the rule
fill.unknown, gear/translate/fill.py), so a tag never reaches a tool.

Rows of pl_notes: fill.call (target the tool, key the code, text the call as JSON, sid the session) and fill.used
(key the code) once the filled call ran."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Optional

from harness.utils.ledger.layout import held_path
from harness.utils.ledger.store import note
from harness.utils.shapes import PlanStore

TAG = re.compile(r"^harness-fill:(?P<code>[0-9a-f]{12})$")
REF = re.compile(r"^sha256:(?P<sha>[0-9a-f]{64}):(?P<path>.+)$", re.DOTALL)  # a file named by hash and path
KEPT, USED ="fill.call", "fill.used"


def tool_of(tool: Any) -> str:
    """The name of a tool as a kept call names it: an MCP tool by its last part (mcp__<server>__create_session is
    create_session, whatever the server is called); another tool by its name.

    Args:
        tool: the tool's name.

    Returns:
        The name.
    """
    name = str(tool or "")
    return name.rsplit("__", 1)[-1] if name.startswith("mcp__") else name


def tag_of(code: str) -> str:
    """The fill tag of a code.

    Args:
        code: 12 hex characters.

    Returns:
        "harness-fill:<code>".
    """
    return f"harness-fill:{code}"


def codes_in(given: Any) -> list[str]:
    """The codes of the fill tags a call holds as values (top level).

    Args:
        given: the call's input.

    Returns:
        Each code, in order; [] when it holds none.
    """
    values = given.values() if isinstance(given, dict) else []
    return [m["code"] for m in (TAG.match(v.strip()) for v in values if isinstance(v, str)) if m]


def keep(port: PlanStore, sid: str, tool: str, call: dict[str, Any]) -> str:
    """Keep a call the harness made for the model to send, and give the tag that stands for it.

    Args:
        port: the ledger port.
        sid: the session that will send it.
        tool: the tool it is for (its last part: create_session, create_file).
        call: the whole input of the call.

    Returns:
        The fill tag.
    """
    text = json.dumps(call, ensure_ascii=False, sort_keys=True)
    at = int(time.time() * 1000)
    code = hashlib.sha256(f"{sid}\n{tool}\n{text}\n{time.time_ns()}".encode("utf-8")).hexdigest()[:12]
    port.write(lambda con, rec: note(con, KEPT, tool_of(tool), code, text, sid, at))
    return tag_of(code)


def kept(port: PlanStore, code: str) -> Optional[dict[str, Any]]:
    """The kept row of a code: {tool, call, sid, used}; None when no call is kept with it.

    Args:
        port: the ledger port.
        code: the tag's code.

    Returns:
        The row, or None.
    """
    rows = port.rows("SELECT target, text, sid FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at DESC LIMIT 1",
                     (KEPT, code))
    if not rows:
        return None
    done = port.rows("SELECT 1 AS x FROM pl_notes WHERE kind = ? AND key = ?", (USED, code))
    return {"tool": rows[0]["target"], "call": json.loads(rows[0]["text"]), "sid": rows[0]["sid"], "used": bool(done)}


def problem(port: PlanStore, sid: str, tool: Any, given: Any) -> str:
    """Why a call's fill tag may not be filled.

    Args:
        port: the ledger port.
        sid: the session that sends the call.
        tool: the tool called.
        given: the call's input.

    Returns:
        "" when the call holds no tag or one tag the hook may fill; else why not (more than one tag, unknown, used,
        kept for another tool or another session).
    """
    codes = codes_in(given)
    if not codes:
        return ""
    if len(codes) > 1:
        return "the call holds more than one fill tag"
    row = kept(port, codes[0])
    if row is None:
        return f"{tag_of(codes[0])} is no call the harness kept"
    if row["used"]:
        return f"{tag_of(codes[0])} was used already"
    if row["tool"] != tool_of(tool):
        return f"{tag_of(codes[0])} is kept for {row['tool']}, not {tool_of(tool)}"
    if row["sid"] != sid:
        return f"{tag_of(codes[0])} is kept for another session"
    return complete(port, row["call"])[1]


def resolve(port: PlanStore, sid: str, tool: Any, given: Any) -> Optional[tuple[str, dict[str, Any]]]:
    """The kept call a short call stands for, when the hook may fill it (problem is "").

    Args:
        port: the ledger port.
        sid: the session that sends the call.
        tool: the tool called.
        given: the call's input.

    Returns:
        (the code, the whole kept input); None when the call holds no tag or it may not be filled.
    """
    codes = codes_in(given)
    if not codes or problem(port, sid, tool, given):
        return None
    row = kept(port, codes[0])
    return (codes[0], row["call"]) if row else None


def complete(port: PlanStore, call: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Put in a kept call what is known only now: the recorded Drive id of the store folder it names by path
    ({"parentId": {"storePath": [...]}}). A file it names by reference ("base64Content": "sha256:<hex>:<path>") is
    checked, not read into the call: the file must still exist and hold that hash, and the call keeps the reference,
    never the file's bytes.

    Args:
        port: the ledger port.
        call: the kept call.

    Returns:
        (the call to send, ""); (the call as kept, why not) when a folder is not recorded yet or a file is missing or
        changed. A call with neither is returned as it is.
    """
    out = dict(call)
    parent = call.get("parentId")
    if isinstance(parent, dict) and isinstance(parent.get("storePath"), list):
        names = [str(n) for n in parent["storePath"]]
        found, known = held_path(port, names)
        if not found or known < len(names):
            first = names[known] if known < len(names) else "/".join(names)
            return call, (f"the store folder {'/'.join(names)} is not recorded yet: find the folder {first} first "
                          "(the harness reads Drive's answer and keeps its id), then send the call again")
        out["parentId"] = found
    content = call.get("base64Content")
    ref = REF.match(content) if isinstance(content, str) else None
    if ref:
        path = ref["path"]
        try:
            data = Path(path).read_bytes()
        except OSError:
            return call, f"the file {path} is missing: make it again, then send the call again"
        if hashlib.sha256(data).hexdigest() != ref["sha"]:
            return call, f"the file {path} changed since the harness kept the call (its sha256 differs)"
    return out, ""


def call_in(port: PlanStore, text: str) -> Optional[dict[str, Any]]:
    """The kept call behind the first fill tag an answer names (e.g. spawn's answer), for a reader of that answer.

    Args:
        port: the ledger port.
        text: an answer of the harness.

    Returns:
        The whole kept call; None when the text names no kept tag.
    """
    found = re.search(r"harness-fill:([0-9a-f]{12})", text or "")
    row = kept(port, found.group(1)) if found else None
    return row["call"] if row else None


def used(port: PlanStore, code: str) -> None:
    """Mark a tag used, once the filled call ran: it is not filled again.

    Args:
        port: the ledger port.
        code: the tag's code.
    """
    at = int(time.time() * 1000)
    port.write(lambda con, rec: note(con, USED, "", code, "", "", at))
