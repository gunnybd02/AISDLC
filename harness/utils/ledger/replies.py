"""Replies (plan 212): the final reply of each turn, kept so that a new session can load an old one (sessions.resume).

At each end of a turn (the Stop hook) the harness reads the session's transcript. After the turn's start line, the
text of each main-thread message that ended the turn (stop reason end_turn) is the reply. A turn held at its end (a
store copy, a step owed) ends again later, so its reply then holds every such text, in order. pl_replies keeps one row
per (session, turn, text), masked and cut like a prompt; the newest row of a turn is its reply. Working notes written
before a tool call, the tool calls and side threads (subagents) are never kept."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

from harness.utils.contracts import now
from harness.utils.ledger import activity, usage
from harness.utils.ledger.mask import stored

MOST = activity.PROMPT_MOST  # the most characters of a reply kept: as many as of a prompt
TAIL = 4 << 20  # the bytes read from a transcript's end first; the whole file when the turn starts before them
NEWEST = ("SELECT text, chars, cut, at FROM pl_replies WHERE sid = ? AND n = ? ORDER BY at DESC, rowid DESC LIMIT 1")


def lines_of(path: str | Path, most: Optional[int] = None) -> tuple[list[dict[str, Any]], bool]:
    """The whole JSON lines of a transcript's end.

    Args:
        path: the transcript (JSON lines).
        most: the bytes read from its end; None for TAIL, 0 for the whole file.

    Returns:
        (the lines that are JSON objects, in order; True when the whole file was read). A half-written last line and
        the cut first line of a part are left out.

    Raises:
        OSError: the file cannot be read.
    """
    most = TAIL if most is None else most
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        start = max(0, size - most) if most else 0
        f.seek(start)
        data = f.read()
    if start:
        data = data[data.find(b"\n") + 1:] if b"\n" in data else b""
    out = []
    for raw in data[:data.rfind(b"\n") + 1].splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict):
            out.append(line)
    return out, start == 0


def is_prompt(line: dict[str, Any]) -> bool:
    """Whether a transcript line, in a transcript with no turn marks, is a prompt: a main-thread user line that is not
    meta, not a compaction summary and holds no tool result.

    Args:
        line: one transcript line.

    Returns:
        True for a prompt line.
    """
    if line.get("type") != "user" or line.get("isSidechain") or line.get("isMeta") or line.get("isCompactSummary"):
        return False
    content = (line.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def turn_start(lines: list[dict[str, Any]]) -> Optional[int]:
    """Where the newest turn starts: the first line marked with the newest turn's prompt id (turnPromptId, which a
    compaction summary inside the turn carries too); with no marked line, the newest prompt line (is_prompt).

    Args:
        lines: transcript lines in order.

    Returns:
        The index of the turn's start line; None when there is none.
    """
    marked = [i for i, line in enumerate(lines) if line.get("type") == "user" and line.get("turnPromptId")]
    if marked:
        newest = lines[marked[-1]]["turnPromptId"]
        return next(i for i in marked if lines[i]["turnPromptId"] == newest)
    prompts = [i for i, line in enumerate(lines) if is_prompt(line)]
    return prompts[-1] if prompts else None


def final_text(lines: list[dict[str, Any]]) -> str:
    """The final reply of the newest turn: the text of each main-thread message that ended the turn, after its start.

    Args:
        lines: transcript lines in order (one content block a line; the lines of a message share its id).

    Returns:
        The texts of the messages whose stop reason is end_turn, in order, joined by a blank line; "" for none.
    """
    start = turn_start(lines)
    if start is None:
        return ""
    texts: dict[str, list[str]] = {}
    ended: set[str] = set()
    for i, line in enumerate(lines[start + 1:]):
        if line.get("type") != "assistant" or line.get("isSidechain"):
            continue
        message = line.get("message") or {}
        key = str(message.get("id") or f"line-{i}")
        for block in message.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "text" and str(block.get("text") or "").strip():
                if block["text"].strip() not in texts.setdefault(key, []):
                    texts[key].append(block["text"].strip())
        if message.get("stop_reason") == "end_turn":
            ended.add(key)
    return "\n\n".join("\n\n".join(parts) for key, parts in texts.items() if key in ended and parts)


def keep(con: sqlite3.Connection, sid: str, n: int, text: str) -> int:
    """Keep a turn's reply once: masked and cut at MOST; the same text of the same turn adds no row.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        n: the turn's number.
        text: the reply.

    Returns:
        1 when a row was added, else 0.
    """
    if not sid or not n or not text.strip():
        return 0
    kept, chars, cut = stored(text, MOST)
    uid = hashlib.sha256(f"{sid}\n{n}\n{kept}".encode("utf-8")).hexdigest()[:32]
    before = con.total_changes
    con.execute("INSERT OR IGNORE INTO pl_replies (uid, sid, n, text, chars, cut, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (uid, sid, n, kept, chars, cut, now()))
    return con.total_changes - before


def read(con: sqlite3.Connection, sid: str, path: str | Path) -> int:
    """Keep the reply of the session's newest turn from its transcript: the end of the file first, the whole file when
    the turn starts before it.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        path: its transcript.

    Returns:
        1 when a row was added, else 0.

    Raises:
        OSError: the transcript cannot be read.
    """
    lines, whole = lines_of(path)
    if turn_start(lines) is None and not whole:
        lines, _ = lines_of(path, 0)
    return keep(con, sid, activity.turn_now(con, sid), final_text(lines))


def read_session(con: sqlite3.Connection, sid: str, config_dir: Optional[str | Path] = None) -> int:
    """Keep the reply of the session's newest turn, its transcript found by its id: the turn-end copy reads it before
    it is made, so the copy holds it. A session id may have an older transcript in another project folder (a session
    that once worked from another folder): only the newest-modified one is read (plan 213). One that cannot be read
    keeps nothing.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        config_dir: Claude Code's own folder; None for CLAUDE_CONFIG_DIR, else ~/.claude.

    Returns:
        The rows added.
    """
    found = list(usage.projects_root(config_dir).glob(f"*/{sid}.jsonl")) if sid else []
    try:
        newest = max(found, key=lambda p: (p.stat().st_mtime, str(p))) if found else None
        return read(con, sid, newest) if newest else 0
    except OSError:
        return 0


def newest(con: sqlite3.Connection, sid: str, n: int) -> Optional[dict[str, Any]]:
    """The reply of one turn: its newest row.

    Args:
        con: a connection to a ledger or the memory.
        sid: the session id.
        n: the turn's number.

    Returns:
        {text, chars, cut, at}; None when the turn has no reply kept.
    """
    row = con.execute(NEWEST, (sid, n)).fetchone()
    return dict(zip(("text", "chars", "cut", "at"), row)) if row else None
