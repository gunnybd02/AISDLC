"""Outside lane: a lane worked by a model that is not Claude, called by API.

The harness is standard library only, so it never imports AIsdk: the model is reached over HTTP at an OpenAI-style
endpoint (the AIsdk gateway, or any server that copies the Chat Completions API). The loop gives the model one tool,
read_file, confined to the lane's folder. Claude Code's hook never sees this model's calls, so the loop writes the rows
itself, as the hook does for a subagent: a tool-call row and a gate span under the lane's key with the lane as agent, and
the tokens of each answer as usage rows. The key is only sent as a header: it is in no row and no answer.

- run_lane: the bounded loop; its answer is the final text, the steps, why it stopped and the tokens;
- read_file: the one tool, refused outside the lane's folder;
- ask: one call of the endpoint."""
from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

from harness.utils.contracts import now
from harness.utils.ledger import activity
from harness.utils.secret import vault

READ_LIMIT = 20000  # characters of a file given back to the model
TIMEOUT = 120  # seconds an endpoint may take for one answer
ERROR_BODY = 4000  # bytes of an error answer that are read
REASON_LIMIT = 200  # characters of the endpoint's reason that are kept
TOOLS = [{"type": "function", "function": {
    "name": "read_file", "description": "Read a text file of the lane's folder; the path is relative to it.",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}}]


class OutsideError(RuntimeError):
    """The endpoint cannot be reached or answers what the loop cannot read."""


class Denied(ValueError):
    """A tool call the lane may not make."""


def read_file(folder: str, path: str) -> str:
    """The text of a file inside the lane's folder.

    Args:
        folder: the lane's folder.
        path: the file, relative to the folder.

    Returns:
        The text, cut at READ_LIMIT characters.

    Raises:
        Denied: the path leaves the folder, or is no file.
    """
    root = Path(folder).resolve()
    target = (root / str(path)).resolve()
    if root != target and root not in target.parents:
        raise Denied(f"{path} is outside the lane's folder")
    if not target.is_file():
        raise Denied(f"{path} is no file of the lane's folder")
    return target.read_text(encoding="utf-8", errors="replace")[:READ_LIMIT]


def reason_of(body: str, key: str) -> str:
    """The endpoint's own reason in the body of an error answer.

    Args:
        body: the body as the endpoint sent it.
        key: the API key, hidden wherever it appears.

    Returns:
        The error message as one short line (at most REASON_LIMIT characters); "" when the body is not JSON or holds no
        message. Nothing else of the body is read: an answer may carry account data beside its error.
    """
    try:
        data = json.loads(body)
    except ValueError:
        return ""
    error = data.get("error") if isinstance(data, dict) else None
    text = error.get("message") if isinstance(error, dict) else error if isinstance(error, str) else ""
    return vault.mask(" ".join(str(text or "").split()), [key])[:REASON_LIMIT]


def ask(endpoint: str, key: str, model: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
    """One call of the endpoint: POST <endpoint>/chat/completions with the model, the messages and the tool.

    Args:
        endpoint: the base URL, such as http://127.0.0.1:8787/v1.
        key: the API key, sent as a bearer header and nowhere else.
        model: the model id, as the endpoint names it.
        messages: the conversation so far.

    Returns:
        The decoded answer.

    Raises:
        OutsideError: no answer, an error status, or a body that is not JSON.
    """
    body = json.dumps({"model": model, "messages": messages, "tools": TOOLS}).encode()
    request = urllib.request.Request(endpoint.rstrip("/") + "/chat/completions", data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            return json.loads(answer.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            body = e.read(ERROR_BODY).decode("utf-8", "replace")
        except OSError:
            body = ""
        why = reason_of(body, key)
        raise OutsideError(f"the endpoint answered {e.code}" + (f": {why}" if why else "")) from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise OutsideError(f"the endpoint gave no usable answer: {type(e).__name__}") from None


def keep_call(con: sqlite3.Connection, sid: str, lane: str, tool: str, status: str, attrs: dict[str, Any]) -> None:
    """Keep one tool call of the lane: a tool-call row and a gate span, the lane as agent.

    Args:
        con: the connection of the transaction.
        sid: the lane's key in the ledger.
        lane: the lane's name.
        tool: the tool the model asked for.
        status: ok or denied.
        attrs: the detail of the span (argument names, the reason); never a key.
    """
    con.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) VALUES (?, ?, ?, '', ?, 0, ?)",
                (sid, lane, tool, now(), uuid.uuid4().hex))
    activity.span(con, sid, "gate", status, tool, {"agent": lane, **attrs})


def keep_usage(con: sqlite3.Connection, sid: str, model: str, mid: str, usage: dict[str, Any]) -> dict[str, int]:
    """Keep the tokens of one answer as usage rows of the lane.

    Args:
        con: the connection of the transaction.
        sid: the lane's key.
        model: the model id.
        mid: the answer's id, so one answer is counted once.
        usage: the endpoint's usage object (prompt_tokens, completion_tokens).

    Returns:
        The tokens kept by type; {} when the endpoint gave none.
    """
    kept = {"input": int(usage.get("prompt_tokens") or 0), "output": int(usage.get("completion_tokens") or 0)}
    for kind, tokens in kept.items():
        if tokens > 0:
            con.execute("INSERT OR IGNORE INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
                        "VALUES (?, ?, ?, ?, ?, '', ?, ?)", (sid, mid, kind, tokens, model, activity.turn_now(con, sid), now()))
    return {k: v for k, v in kept.items() if v > 0}


def use_tool(con: sqlite3.Connection, sid: str, lane: str, folder: str, call: dict[str, Any]) -> str:
    """Run one tool call of the model and keep it.

    Args:
        con: the connection of the transaction.
        sid: the lane's key.
        lane: the lane's name.
        folder: the lane's folder.
        call: the tool call as the endpoint gave it.

    Returns:
        The text to give back to the model, an error line when the call was denied.
    """
    fn = call.get("function") or {}
    name = str(fn.get("name") or "")
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except ValueError:
        args = {}
    names = sorted(args) if isinstance(args, dict) else []
    try:
        if name != "read_file":
            raise Denied(f"the lane has no tool {name!r}")
        text = read_file(folder, str(args.get("path") or ""))
    except Denied as e:
        keep_call(con, sid, lane, name or "unknown", "denied", {"args": names, "why": str(e)})
        return f"refused: {e}"
    keep_call(con, sid, lane, name, "ok", {"args": names})
    return text


def run_lane(con: sqlite3.Connection, sid: str, lane: str, folder: str, task: str, endpoint: str, model: str, key: str,
             max_steps: int = 8, call: Callable[..., dict[str, Any]] = ask) -> dict[str, Any]:
    """Work a task with an outside model: ask, run the tools it names, ask again, until it answers or the cap.

    Args:
        con: the connection of the transaction; every call and every answer's tokens are kept in it.
        sid: the lane's key in the ledger.
        lane: the lane's name.
        folder: the lane's folder, the only place read_file reads.
        task: what the lane is to do.
        endpoint: the endpoint's base URL.
        model: the model id.
        key: the API key.
        max_steps: how many answers the loop takes at most.
        call: the function that asks the endpoint (a test gives its own).

    Returns:
        {"text", "steps", "stop" (done, empty or cap), "tokens" by type, "finish" (the last answer's finish reason)}.
        empty: the model sent no text and asked for no tool.

    Raises:
        OutsideError: the endpoint failed.
    """
    messages: list[dict[str, Any]] = [{"role": "system", "content": f"You are lane {lane}. Use read_file to read; answer when done."},
                                      {"role": "user", "content": task}]
    tokens: dict[str, int] = {}
    for step in range(1, max_steps + 1):
        answer = call(endpoint, key, model, messages)
        for kind, n in keep_usage(con, sid, model, str(answer.get("id") or uuid.uuid4().hex), answer.get("usage") or {}).items():
            tokens[kind] = tokens.get(kind, 0) + n
        choices = answer.get("choices") or []
        if not choices:
            raise OutsideError("the endpoint answered with no choice")
        message = choices[0].get("message") or {}
        calls = message.get("tool_calls") or []
        if not calls:
            text = str(message.get("content") or "")
            return {"text": text, "steps": step, "stop": "done" if text.strip() else "empty", "tokens": tokens,
                    "finish": str(choices[0].get("finish_reason") or "")}
        messages.append({"role": "assistant", "content": message.get("content"), "tool_calls": calls})
        for one in calls:
            messages.append({"role": "tool", "tool_call_id": one.get("id", ""), "content": use_tool(con, sid, lane, folder, one)})
    return {"text": "", "steps": max_steps, "stop": "cap", "tokens": tokens, "finish": ""}
