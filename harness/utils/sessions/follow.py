"""Follow (plan 220): after one sessions.resume call the hook names each next step of the load itself, so the model
makes one harness call and then only the Drive calls: 5 tool calls for a load by name, where plan 214 took 9 (a resume
call before each Drive call, only to ask what comes next).

- started: the resume action keeps what its caller wants (WANTED: the name, the turns, the move just said) when its
  answer is a move, and ends a want when its answer is the brief or an end.
- seen: after a Drive search under the store, the runner gives the next move as a note, once per move. A note holds
  10,000 characters at most, so never the brief: it asks for one resume call.
- asked, after: the answer of a caught download the load asked for (the sessions index, a copy resume named) gets the
  next move, or the brief with its end line, added (build.py: what the model sees in the download's place). Never a
  key file's answer, never a child's copy at a plan's close. A brief over MOST characters is not added: the answer
  asks for one resume call.

A want is followed for FRESH_MS after its last step, and each move is said once. Resume's own words stay the fallback:
call it again when no next step is named. A fault here never changes a hook answer: seen then gives no note, and after
gives the caught answer as it was."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional

from harness.utils.ledger import fetch, store, storeplans
from harness.utils.sessions import resume
from harness.utils.shapes import PlanStore

WANTED = "sessions.resume_wanted"  # pl_notes: key the session, text {name, turns, said, done}; the newest row counts
FRESH_MS = 10 * 60 * 1000  # a want is followed this long after its last step
MOST = 40_000  # the most characters of a brief added to a download's answer (the limit of one is not documented)
HEAD = "Session load: "
NEXT = "\nNext step of the load: "
BRIEF_HEAD = "\nThe load is done. The brief:\n"
END_LINE = "\nEnd of the brief: it is whole, and no further sessions.resume call is needed."
LONG = "Its brief is too long to ride in this answer: run sessions.resume {args} once for it."
HELD = "The session's newest copy is in the memory already: run sessions.resume {args} once for its brief."


def args_of(want: dict[str, Any]) -> str:
    """The arguments of the resume call a want stands for, as JSON."""
    return json.dumps({"name": want["name"]}) if want.get("name") else "{}"


def digest(words: str) -> str:
    """The mark of some words: said once means the same mark is not said again."""
    return hashlib.sha256(words.encode("utf-8")).hexdigest()[:16]


def keep(port: PlanStore, sid: str, want: dict[str, Any]) -> None:
    """Keep a session's want as it is now (a new row: the newest counts, and its time is the want's last step).

    Args:
        port: the ledger port.
        sid: the session the want is of.
        want: {name, turns, said, done}.
    """
    text = json.dumps(want, sort_keys=True)
    port.write(lambda con, rec: store.note(con, WANTED, "follow", sid, text, sid, int(time.time() * 1000)))


def wanted(port: PlanStore, sid: str) -> Optional[dict[str, Any]]:
    """What a session's resume call wants, while it is followed.

    Args:
        port: the ledger port.
        sid: the session.

    Returns:
        {name, turns, said, done}; None for no want, an ended one, or one whose last step is FRESH_MS old.
    """
    rows = port.rows("SELECT text, at FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at DESC, rowid DESC LIMIT 1",
                     (WANTED, sid))
    if not rows or int(time.time() * 1000) - int(rows[0]["at"] or 0) >= FRESH_MS:
        return None
    want = json.loads(rows[0]["text"])
    return None if not isinstance(want, dict) or want.get("done") else want


def said(port: PlanStore, sid: str, want: dict[str, Any], words: str) -> bool:
    """Whether these words were the last said for a want; when not, they are kept as said now.

    Args:
        port: the ledger port.
        sid: the session.
        want: its want.
        words: the move's words.

    Returns:
        True when the same words were said last (say nothing again).
    """
    if want.get("said") == digest(words):
        return True
    keep(port, sid, {**want, "said": digest(words)})
    return False


def started(port: PlanStore, sid: str, name: str, turns: int, kind: str, words: str) -> None:
    """After sessions.resume answered a load (no sid): keep what its caller wants when the answer is a move, so the hook
    names the next steps; end a want when the answer is the brief or an end. A fault keeps nothing: the load then goes
    the old way, a resume call after each Drive call.

    Args:
        port: the ledger port.
        sid: the session that called; "" when none is known (nothing is kept).
        name: the session's name it asked for; "" for the newest other session.
        turns: how many turns its brief gives.
        kind: the answer's kind (resume.MOVE, BRIEF or END).
        words: the answer's words (a move's are kept as said).
    """
    if not sid:
        return
    try:
        if kind == resume.MOVE:
            keep(port, sid, {"name": str(name).strip(), "turns": int(turns), "said": digest(words), "done": False})
            return
        want = wanted(port, sid)
        if want:
            keep(port, sid, {**want, "done": True})
    except Exception:  # the want is a help, never a reason for resume to fail
        return


def seen(port: PlanStore, event: Any) -> list[str]:
    """After a Drive search under the store: the next move of this session's load, once.

    Args:
        port: the ledger port.
        event: the hook call (only the PostToolUse of a Drive search that names the store folder counts).

    Returns:
        One note with the next move (or why the load ends, or to call resume once for a brief held already); [] when
        there is no want, the move was said already, or anything failed.
    """
    try:
        sid = str(getattr(event, "session", "") or "")
        if not sid or not storeplans.under_store(event):
            return []
        want = wanted(port, sid)
        if not want:
            return []
        kind, words = resume.flow(port, want["name"], int(want["turns"]))
        if kind == resume.END:
            keep(port, sid, {**want, "done": True})
            return [HEAD + words]
        if kind == resume.BRIEF:  # too long for a note
            words = HELD.format(args=args_of(want))
        return [] if said(port, sid, want, words) else [HEAD + words]
    except Exception:  # a fault in the follow never fails the hook: resume's own words are the fallback
        return []


def asked(state: str | Path, data: Any) -> bool:
    """Whether a hook payload is the answer of a download a load asked for: the sessions index, or a copy resume
    named. Read before the catch (fetch.caught), which drops the expected entry.

    Args:
        state: the harness's state folder.
        data: the hook's payload.

    Returns:
        True for the PostToolUse of such a download; False for any other call, a key file, a child's copy at a close.
    """
    try:
        if data.get("hook_event_name") != "PostToolUse":
            return False
        entry = fetch.read(state).get(str((data.get("tool_input") or {}).get("fileId") or ""))
        return bool(entry) and (entry.get("kind") == "index" or entry.get("child") == resume.CHILD)
    except Exception:
        return False


def added(shown: Any, extra: str) -> Any:
    """A caught answer with words added to its text, in the shapes vault.shaped gives.

    Args:
        shown: the answer the model sees: a list of content blocks, an object with content, or a string.
        extra: the words to add.

    Returns:
        The answer with the words added to its last text; the answer itself when its shape has no text to add to.
    """
    if isinstance(shown, str):
        return shown + extra
    if isinstance(shown, list) and shown and isinstance(shown[-1], dict) and isinstance(shown[-1].get("text"), str):
        return shown[:-1] + [{**shown[-1], "text": shown[-1]["text"] + extra}]
    if isinstance(shown, dict) and isinstance(shown.get("content"), list):
        return {**shown, "content": added(shown["content"], extra)}
    return shown


def after(port: PlanStore, sid: str, shown: Any) -> Any:
    """After a caught download a load asked for: the answer with the load's next move added, or its brief.

    Args:
        port: the ledger port.
        sid: the session whose call it was.
        shown: the answer the model sees in the download's place (the index's rows read, the copy joined).

    Returns:
        The answer with the next move added (once), or the brief with its end line (the want then ends), or why the
        load ends; the answer as it was when there is no want, the move was said already, or anything failed.
    """
    try:
        want = wanted(port, sid) if sid else None
        if not want:
            return shown
        kind, words = resume.flow(port, want["name"], int(want["turns"]))
        if kind == resume.BRIEF and len(words) > MOST:
            kind, words = resume.MOVE, LONG.format(args=args_of(want))
        if kind == resume.MOVE and want.get("said") == digest(words):
            return shown
        extra = NEXT + words if kind == resume.MOVE else \
            BRIEF_HEAD + words + END_LINE if kind == resume.BRIEF else "\n" + words
        out = added(shown, extra)
        if out == shown:  # no text to add to: nothing is marked, and resume's own words are the fallback
            return shown
        keep(port, sid, {**want, "said": digest(words)} if kind == resume.MOVE else {**want, "done": True})
        return out
    except Exception:  # never lose the caught answer
        return shown
