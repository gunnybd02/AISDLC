"""Origin: who a turn came from, kept as origin spans (docs/12-ledger.md). Each turn has one or more:
user (a typed prompt), checkin (a scheduled task this session made itself), github (activity on a watched pull request),
peer (another session's message), trigger (any other scheduled task) and task (a background command or agent ended).
The prompt gives the first span; each notification a turn reads with the notifications tool gives one more. An origin
that cannot be read counts as peer: the rule on request actions fails closed. The words only; never the text."""
from __future__ import annotations

import re
import sqlite3
from typing import Any, Optional

from harness.utils.contracts import Event
from harness.utils.ledger import activity

USER, CHECKIN, GITHUB, PEER, TRIGGER, TASK = "user", "checkin", "github", "peer", "trigger", "task"
ORIGINS = (USER, CHECKIN, GITHUB, PEER, TRIGGER, TASK)
SPAN = "origin"  # the kind of a span that keeps one origin word
MINE = "mine"  # the kind of a span that keeps the id of a scheduled task this session made
MAKERS = ("send_later", "create_trigger")  # the tools whose answer gives the id of a task this session made
TRIGGER_ID = re.compile(r"\btrig_[A-Za-z0-9]+")
SUMMARY = re.compile(r"<summary>(.*?)</summary>", re.S)
# What a notice's summary may say, in the order read: (words found in the lowercase summary, the origin they mean).
KINDS = ((("github", "pull request", "check run"), GITHUB),
         (("cross-session", "message from session", "another session", "peer"), PEER),
         (("scheduled", "trigger", "cron"), TRIGGER),
         (("background", "agent", "command", "task", "shell", "monitor"), TASK))
PENDING = ("unread notification",)  # a notice that says notifications wait: their answer gives the origins
QUEUED = "queued-remote-notifications"  # the task-type of such a notice
HEADER = re.compile(r"^--- Notification \d+ of \d+[^\n]*---[ \t]*$", re.M)  # the live one holds id, origin, times
HEADER_ORIGIN = re.compile(r"· origin: (.*?)(?: · |\s*---\s*$)")


def kinds_of_summary(summary: str) -> list[str]:
    """The origins a notice's summary names.

    Args:
        summary: the text of the notice's summary.

    Returns:
        Each origin one of its words names, once, in the order of KINDS; [] when none.
    """
    low = f" {' '.join(str(summary).lower().split())} "
    return [origin for words, origin in KINDS if any(w in low for w in words)]


def of_prompt(text: str) -> list[str]:
    """The origins of a prompt as the hook got it.

    Args:
        text: the prompt.

    Returns:
        [user] for a typed prompt; for a notice the origins its summary names (a background command or agent: task);
        [peer] for a peer's message or a notice whose summary cannot be read; [] for a notice that only says that
        notifications wait (each one's origin comes with its answer).
    """
    text = str(text or "")
    if activity.PEER in text:
        return [PEER]
    if not text.lstrip().startswith(activity.NOTICE):
        return [USER]
    found = SUMMARY.search(text)
    summary = found.group(1) if found else ""
    if QUEUED in text or any(w in summary.lower() for w in PENDING):
        return []  # notifications wait: the read alone gives each origin
    return kinds_of_summary(summary) or [PEER]


def keep(con: sqlite3.Connection, sid: str, origin: str, via: str) -> None:
    """Keep one origin span in the session's newest turn.

    Args:
        con: the connection of the transaction.
        sid: the session id ("" keeps nothing).
        origin: one of ORIGINS.
        via: where it was read (prompt, notifications).
    """
    if sid:
        activity.span(con, sid, SPAN, "ok", origin, {"via": via})


def from_prompt(con: sqlite3.Connection, sid: str, text: str) -> list[str]:
    """Keep the origin spans of a prompt, in the turn it opened.

    Args:
        con: the connection of the transaction.
        sid: the session id.
        text: the prompt.

    Returns:
        The origins kept.
    """
    found = of_prompt(text)
    for origin in found:
        keep(con, sid, origin, "prompt")
    return found


def mine(con: sqlite3.Connection, sid: str) -> set[str]:
    """The ids of the scheduled tasks this session made.

    Args:
        con: an open connection to the ledger.
        sid: the session id.

    Returns:
        The trigger ids kept by remember.
    """
    return {r[0] for r in con.execute("SELECT name FROM pl_spans WHERE sid = ? AND kind = ?", (sid, MINE))}


def remember(con: sqlite3.Connection, event: Event) -> int:
    """Keep the id a session's send_later or create_trigger answer gave, so its own wake-ups are known as check-ins.

    Args:
        con: the connection of the transaction.
        event: the hook call (only a PostToolUse of a tool in MAKERS is read).

    Returns:
        The number of new ids kept.
    """
    if event.kind != "PostToolUse" or not event.session or not (event.tool or "").endswith(MAKERS):
        return 0
    known = mine(con, event.session)
    ids = {i for text in activity.texts(event.response) for i in TRIGGER_ID.findall(text)} - known
    for one in sorted(ids):
        activity.span(con, event.session, MINE, "ok", one, {"tool": event.tool})
    return len(ids)


def of_notification(content: str, origin: str, made: set[str]) -> str:
    """The origin of one notification.

    Args:
        content: its text.
        origin: the host's own word for it ("" when none).
        made: the ids of the scheduled tasks this session made.

    Returns:
        github, peer, checkin (a trigger this session made), trigger (any other) or task; peer when it cannot be read.
    """
    word, text = str(origin or "").lower(), str(content or "")
    ids = TRIGGER_ID.findall(text)
    if activity.PEER in text or "send_message" in word or "peer" in word:
        return PEER
    if "github" in word or 'source="github"' in text.lower():
        return GITHUB
    if any(w in word for w in ("trigger", "schedule", "cron")) or ids:
        return CHECKIN if ids and ids[0] in made else TRIGGER
    if any(w in word for w in ("task", "background", "agent")):
        return TASK
    return PEER


def notifications(answer: Any) -> list[tuple[str, str]]:
    """The notifications in an answer of the notifications tool.

    Args:
        answer: the answer (an object holding notifications[], a string, or anything else).

    Returns:
        (content, the host's origin word) per notification; a text without the object gives one per
        "--- Notification" part.
    """
    if isinstance(answer, dict) and isinstance(answer.get("notifications"), list):
        return [(str(n.get("content", "")), str(n.get("origin", ""))) for n in answer["notifications"]
                if isinstance(n, dict)]
    out: list[tuple[str, str]] = []
    for text in activity.texts(answer):
        heads = list(HEADER.finditer(text))
        if not heads:  # no header: the text is one notification
            out += [(text, "")] if text.strip() else []
        for i, head in enumerate(heads):  # the text before the first header is the host's preamble: dropped
            body = text[head.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            word = HEADER_ORIGIN.search(head.group(0))
            out.append((body, word.group(1) if word else ""))
    return out


def from_answer(con: sqlite3.Connection, event: Event) -> list[str]:
    """Keep one origin span per notification an answer of the notifications tool holds.

    Args:
        con: the connection of the transaction.
        event: the hook call (only a PostToolUse of the notifications tool is read).

    Returns:
        The origins kept.
    """
    if event.kind != "PostToolUse" or event.tool != activity.NOTIFICATIONS or not event.session:
        return []
    made = mine(con, event.session)
    found = [of_notification(c, o, made) for c, o in notifications(event.response)]
    for origin in found:
        keep(con, event.session, origin, "notifications")
    return found


def of_turn(port: Any, sid: str) -> list[str]:
    """The origins of the session's newest turn.

    Args:
        port: anything with read(fn) that runs fn(con) on the ledger and gives None when there is none.
        sid: the session id.

    Returns:
        The distinct words kept for the turn, sorted. An origin that cannot be read (no turn, no span, an unknown
        word, a fault) counts as peer.
    """
    def look(con: sqlite3.Connection) -> list[str]:
        n = activity.turn_now(con, sid)
        return [r[0] for r in con.execute("SELECT name FROM pl_spans WHERE sid = ? AND turn = ? AND kind = ?",
                                          (sid, n, SPAN))]
    try:
        words: Optional[list[str]] = port.read(look)
    except Exception:  # fail closed
        words = None
    if not words or any(w not in ORIGINS for w in words):
        return [PEER]
    return sorted(set(words))
