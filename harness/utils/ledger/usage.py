"""Usage: the tokens of a session, read from its transcript by the harness (docs/12-ledger.md), as rows of the
caller's transaction. Claude Code writes one line per content block of a reply, each with the reply's id, model and
usage; read_new reads the whole new lines from the offset kept for the file and keeps
- pl_usage: one row per message and token type (input, output, cache_write, cache_read) with tokens above 0; a
  message already kept is skipped, so reading twice changes nothing;
- pl_spans: one llm span per new message, in the turn it fell in;
- pl_session_meta: the model and effort the session last ran with;
- pl_usage_offsets: how far the file is read.
Usage outlives the transcript. pl_prices holds list prices (seed, only into an empty table): the cost of the retro
views is tokens times these rates, a conversion and not a bill; a model with no price costs 0 there."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from harness.utils.contracts import now

TYPES = {"input_tokens": "input", "output_tokens": "output", "cache_creation_input_tokens": "cache_write",
         "cache_read_input_tokens": "cache_read"}
WRITE, WRITE_1H, LONG_FROM = "cache_write", "cache_write_1h", 100_000  # 1-hour writes are their own type; a prompt over 100K is priced on a long card
PRICED_FROM = "2025-01-01"
# List prices in USD per million tokens (input, output, cache read), as published on 2026-11-03. A cache write is
# 1.25 times the input price, a 1-hour cache write 2 times. Each pattern is one exact model id, so no usage row matches two prices.
LIST_PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20), "claude-mythos-5-2": (8.0, 40.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 1.0), "claude-mythos-5-1": (10.0, 50.0, 1.0), "claude-fable-5": (10.0, 50.0, 1.0),
    "claude-opus-5-5": (4.0, 20.0, 0.20), "claude-opus-5": (5.0, 25.0, 0.5), "claude-opus-4-8": (5.0, 25.0, 0.5),
    "claude-opus-4-7": (5.0, 25.0, 0.5), "claude-opus-4-6": (5.0, 25.0, 0.5),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10), "claude-sonnet-5": (2.0, 10.0, 0.2), "claude-sonnet-4-6": (3.0, 15.0, 0.3),
    "claude-haiku-5-5": (0.10, 0.50, 0.01), "claude-haiku-4-5": (1.0, 5.0, 0.1),
    "claude-haiku-5-5:long": (0.50, 2.50, 0.05),  # the long card of Haiku 5.5: a prompt over 100K tokens
}
LONG_CARDS = {"claude-haiku-5-5": "claude-haiku-5-5:long"}  # model -> the model key of its long card


def at_of(stamp: Any) -> int:
    """The time of a transcript line in ms.

    Args:
        stamp: the line's timestamp (ISO 8601 text, as Claude Code writes it).

    Returns:
        Milliseconds since the epoch; the time now when the stamp cannot be read.
    """
    try:
        return int(datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return now()


def new_lines(path: str | Path, offset: int) -> tuple[list[dict[str, Any]], int]:
    """The whole lines of a transcript after an offset, as JSON objects.

    Args:
        path: the transcript file (JSON lines).
        offset: the byte the file is read from; one beyond the file's size reads it from its start (a file written
            again shorter).

    Returns:
        (the lines that are JSON objects, the offset after the last whole line); a half-written last line waits.

    Raises:
        OSError: the file cannot be read.
    """
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size
        start = offset if 0 <= offset <= size else 0
        f.seek(start)
        data = f.read()
    whole = data[:data.rfind(b"\n") + 1]
    lines = []
    for raw in whole.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict):
            lines.append(line)
    return lines, start + len(whole)


def messages(lines: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """The replies of the model among transcript lines, one per message id.

    Args:
        lines: transcript lines as JSON objects.

    Yields:
        {id, model, effort, at, tokens: {token type: count above 0}} for each reply that names its id and usage; a
        message that spans several lines is given once, with the usage of its last line.
    """
    found: dict[str, dict[str, Any]] = {}
    for line in lines:
        message = line.get("message")
        if line.get("type") != "assistant" or not isinstance(message, dict):
            continue
        used, mid = message.get("usage"), message.get("id")
        if not isinstance(used, dict) or not isinstance(mid, str) or not mid:
            continue
        tokens = {kind: used[key] for key, kind in TYPES.items()
                  if isinstance(used.get(key), int) and not isinstance(used[key], bool) and used[key] > 0}
        made = used.get("cache_creation")  # writes by lifetime; with no split, all stay cache_write
        hour = min(made.get("ephemeral_1h_input_tokens") or 0, tokens.get(WRITE, 0)) if isinstance(made, dict) else 0
        if isinstance(hour, int) and hour > 0:
            tokens[WRITE_1H] = hour
            tokens[WRITE] -= hour
            tokens = {k: n for k, n in tokens.items() if n}
        model = card = str(message.get("model") or "")
        if model in LONG_CARDS and sum(n for k, n in tokens.items() if k != "output") > LONG_FROM:
            card = LONG_CARDS[model]  # the whole message is priced on its long card
        found[mid] = {"id": mid, "model": model, "card": card, "effort": str(line.get("effort") or ""),
                      "at": at_of(line.get("timestamp")), "tokens": tokens}
    yield from found.values()


def offset_of(con: sqlite3.Connection, sid: str, name: str) -> int:
    """How far a transcript file is read.

    Args:
        con: an open connection to the ledger.
        sid: the session id.
        name: the transcript's file name.

    Returns:
        The byte offset kept; 0 for a file not read yet.
    """
    row = con.execute("SELECT offset FROM pl_usage_offsets WHERE sid = ? AND file = ?", (sid, name)).fetchone()
    return row[0] if row else 0


def kept(con: sqlite3.Connection, sid: str, mid: str) -> bool:
    """Whether a message's usage is in the ledger already.

    Args:
        con: an open connection to the ledger.
        sid: the session id.
        mid: the message id.

    Returns:
        True when pl_usage holds a row of the message.
    """
    return con.execute("SELECT 1 FROM pl_usage WHERE sid = ? AND message_id = ?", (sid, mid)).fetchone() is not None


def pending(con: sqlite3.Connection, sid: str, path: str | Path) -> tuple[int, int]:
    """What a transcript holds that the ledger lacks, without writing.

    Args:
        con: an open connection to the ledger.
        sid: the session id.
        path: the transcript file.

    Returns:
        (the messages not kept yet, their tokens), read from the offset kept.

    Raises:
        OSError: the file cannot be read.
    """
    lines, _ = new_lines(path, offset_of(con, sid, Path(path).name))
    new = [m for m in messages(lines) if m["tokens"] and not kept(con, sid, m["id"])]
    return len(new), sum(sum(m["tokens"].values()) for m in new)


def tokens_of(con: sqlite3.Connection, sid: str) -> int:
    """The tokens the ledger holds for a session.

    Args:
        con: an open connection to the ledger.
        sid: the session id.

    Returns:
        The sum of its pl_usage rows; 0 when it has none.
    """
    return con.execute("SELECT COALESCE(SUM(tokens), 0) FROM pl_usage WHERE sid = ?", (sid,)).fetchone()[0]


def keep_message(con: sqlite3.Connection, sid: str, name: str, m: dict[str, Any]) -> None:
    """Keep the usage rows of one message, or set them to its newer counts: a reply written in parts is read again
    when its later lines are written, and its rows then take the final counts (one row per type, never two).

    Args:
        con: the connection of the transaction.
        sid: the session id.
        name: the transcript's file name.
        m: one message (messages).
    """
    turn = con.execute("SELECT MAX(n) FROM pl_turns WHERE sid = ? AND started_at <= ?", (sid, m["at"])).fetchone()[0] or 0
    for kind, tokens in m["tokens"].items():
        con.execute("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(sid, message_id, token_type) "
                    "DO UPDATE SET tokens = excluded.tokens, model = excluded.model",
                    (sid, m["id"], kind, tokens, m["card"], name, turn, m["at"]))


def read_new(con: sqlite3.Connection, sid: str, path: str | Path, main: bool = True) -> int:
    """Keep the usage of the new lines of a session's transcript.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        path: the transcript file.
        main: True for the session's main transcript: its model and effort are the session's.

    Returns:
        The number of messages newly kept (a message kept already counts once, however often it is read).

    Raises:
        OSError: the file cannot be read; nothing is kept then.
    """
    name = Path(path).name
    lines, end = new_lines(path, offset_of(con, sid, name))
    count, last = 0, None
    for m in messages(lines):
        last = m
        if not m["tokens"]:
            continue
        fresh = not kept(con, sid, m["id"])
        keep_message(con, sid, name, m)
        if not fresh:
            continue
        turn = con.execute("SELECT MAX(n) FROM pl_turns WHERE sid = ? AND started_at <= ?", (sid, m["at"])).fetchone()[0] or 0
        con.execute("INSERT INTO pl_spans (uid, sid, turn, parent, kind, status, name, ms, done, attrs, at) VALUES "
                    "(?, ?, ?, '', 'llm', 'ok', ?, 0, 1, ?, ?)", (uuid.uuid4().hex, sid, turn, m["model"], json.dumps(
                        {"model": m["model"], "message": m["id"], "file": name}), m["at"]))
        count += 1
    if main and last and last["model"]:
        con.execute("INSERT INTO pl_session_meta (sid, model, effort, at) VALUES (?, ?, ?, ?) ON CONFLICT(sid) DO UPDATE "
                    "SET model = excluded.model, effort = excluded.effort, at = excluded.at",
                    (sid, last["model"], last["effort"], now()))
    con.execute("INSERT INTO pl_usage_offsets (sid, file, offset, at) VALUES (?, ?, ?, ?) ON CONFLICT(sid, file) DO UPDATE "
                "SET offset = excluded.offset, at = excluded.at", (sid, name, end, now()))
    return count


def refill_1h(con: sqlite3.Connection, config_dir: Optional[str | Path] = None) -> int:
    """Give kept messages written before the split by lifetime their 1-hour part, where their transcript still holds
    it (cache_write takes the rest, cache_write_1h is added). Returns the number of messages changed."""
    changed, sql = 0, "SELECT model, file, turn, at FROM pl_usage WHERE sid = ? AND message_id = ? AND token_type = ?"
    for sid, path in transcripts(config_dir):
        try:
            lines, _ = new_lines(path, 0)
        except OSError:
            continue
        for m in messages(lines):
            hour, key = m["tokens"].get(WRITE_1H), (sid, m["id"])
            row = con.execute(sql, (*key, WRITE)).fetchone() if hour and kept(con, *key) else None
            if not row or con.execute(sql, (*key, WRITE_1H)).fetchone():
                continue
            con.execute("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*key, WRITE_1H, hour, *row))
            con.execute("UPDATE pl_usage SET tokens = ? WHERE sid = ? AND message_id = ? AND token_type = ?",
                        (m["tokens"].get(WRITE, 0), *key, WRITE))
            con.execute("DELETE FROM pl_usage WHERE tokens = 0 AND sid = ? AND message_id = ?", key)
            changed += 1
    return changed


def seed_prices(con: sqlite3.Connection) -> int:
    """Add each list price row pl_prices lacks (by model, token type and date; a row there keeps its rate), and give
    kept messages their 1-hour cache part.

    Args:
        con: the connection of the transaction.

    Returns:
        The number of price rows written.
    """
    refill_1h(con)  # a write also gives kept messages their 1-hour part
    before = con.total_changes
    for model, (price_in, price_out, price_read) in LIST_PRICES.items():
        for kind, rate in (("input", price_in), ("output", price_out), (WRITE, price_in * 1.25),
                           (WRITE_1H, price_in * 2), ("cache_read", price_read)):
            con.execute("INSERT INTO pl_prices (model_pattern, token_type, rate, per_tokens, from_date, at) SELECT ?, ?, ?, "
                        "1000000, ?, ? WHERE NOT EXISTS (SELECT 1 FROM pl_prices WHERE model_pattern = ? AND "
                        "token_type = ? AND from_date = ?)", (model, kind, rate, PRICED_FROM, now(), model, kind, PRICED_FROM))
    return con.total_changes - before


def projects_root(config_dir: Optional[str | Path] = None) -> Path:
    """Claude Code's projects folder.

    Args:
        config_dir: Claude Code's own folder; None for CLAUDE_CONFIG_DIR, else ~/.claude.

    Returns:
        <folder>/projects.
    """
    return Path(config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def transcripts(config_dir: Optional[str | Path] = None) -> list[tuple[str, Path]]:
    """The main transcripts of the sessions on this machine.

    Args:
        config_dir: Claude Code's own folder; None for CLAUDE_CONFIG_DIR, else ~/.claude.

    Returns:
        (session id, transcript file) of each <folder>/projects/<project>/<session id>.jsonl, sorted by path.
    """
    return [(p.stem, p) for p in sorted(projects_root(config_dir).glob("*/*.jsonl"))]


def read_session(con: sqlite3.Connection, sid: str, config_dir: Optional[str | Path] = None) -> int:
    """Keep the usage a session holds in its transcript up to now: an export or a handback reads it mid-turn, so the
    copy or the receipt holds the tokens so far. A transcript that cannot be read is skipped; the turn's end reads it
    again, and a message kept already is not counted twice.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        config_dir: Claude Code's own folder; None for CLAUDE_CONFIG_DIR, else ~/.claude.

    Returns:
        The number of messages newly kept.
    """
    count = 0
    for path in sorted(projects_root(config_dir).glob(f"*/{sid}.jsonl")) if sid else []:
        try:
            count += read_new(con, sid, path)
        except OSError:
            continue
    return count


def summary_of(con: sqlite3.Connection, sid: str) -> dict[str, Any]:
    """The session's tokens per model and per token type, and its count of tool calls, as the ledger holds them now.

    Args:
        con: an open connection to the ledger.
        sid: the session id.

    Returns:
        {"tokens": {model: {token type: tokens}}, "toolCalls": the count of its tool-call rows}; the token types are
        input, output, cache_read and cache_write.
    """
    tokens: dict[str, dict[str, int]] = {}
    for model, kind, n in con.execute("SELECT model, token_type, SUM(tokens) FROM pl_usage WHERE sid = ? "
                                      "GROUP BY model, token_type ORDER BY model, token_type", (sid,)):
        tokens.setdefault(model or "", {})[kind] = n
    calls = con.execute("SELECT COUNT(*) FROM act_tool_calls WHERE sid = ?", (sid,)).fetchone()[0]
    return {"tokens": tokens, "toolCalls": calls}


def parse_line(text: str) -> Optional[dict[str, Any]]:
    """The usage a handback's words hold: the last line that starts with "Usage: " and reads as a JSON object.

    Args:
        text: a handback comment's body.

    Returns:
        The object (tokens per model and token type, toolCalls); None when no line holds one.
    """
    found = None
    for line in str(text or "").splitlines():
        if line.startswith("Usage: "):
            try:
                value = json.loads(line[len("Usage: "):])
            except ValueError:
                continue
            if isinstance(value, dict):
                found = value
    return found


def handback_line(port: Any, sid: str) -> str:
    """The usage line of a handback's words: the session's tokens per model, read from its transcript up to now, and
    its count of tool calls, as compact JSON after "Usage: ".

    Args:
        port: the ledger port (its write).
        sid: the session id.

    Returns:
        "Usage: {json}" of {"tokens": {model: {token type: tokens}}, "toolCalls": n}.
    """
    use = port.write(lambda con, rec: session_use(con, sid))
    return "Usage: " + json.dumps(use, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def session_use(con: sqlite3.Connection, sid: str, config_dir: Optional[str | Path] = None) -> dict[str, Any]:
    """Read the session's transcript up to now, then its summary: what a copy or a handback reports of its tokens.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        config_dir: Claude Code's own folder; None for CLAUDE_CONFIG_DIR, else ~/.claude.

    Returns:
        summary_of after the read.
    """
    read_session(con, sid, config_dir)
    return summary_of(con, sid)
