"""Names (plan 214): a session's platform id, its app title and its own Drive folder's name, for the sessions index
(utils/sessions/index.py) and its copies' folder (utils/ledger/layout.py).

- The platform id comes from the environment: CLAUDE_CODE_REMOTE_SESSION_ID holds cse_<id> for the session session_<id>;
  a session with none (on a computer) is named by its Claude Code session id.
- The title is the one the user sees in the Claude app. The hook keeps it from an answer of get_session about this
  session only (registry.keep calls keep_title): a pl_notes row of kind TITLE, key the platform id, text the title. No
  other session's words are kept."""
from __future__ import annotations

import os
import re
import time
import uuid
from typing import Any

from harness.utils.ledger import childcost
from harness.utils.shapes import PlanStore

ENV = "CLAUDE_CODE_REMOTE_SESSION_ID"
TITLE = "sessions.title"
MOST = 120  # the most characters of a title kept


def own_id(sid: str = "") -> str:
    """This session's platform id.

    Args:
        sid: the Claude Code session id, the name when the environment holds none.

    Returns:
        session_<id> from CLAUDE_CODE_REMOTE_SESSION_ID (cse_<id>); else that variable as it is; else sid.
    """
    raw = os.environ.get(ENV, "").strip()
    if raw.startswith("cse_"):
        return "session_" + raw[len("cse_"):]
    return raw or str(sid or "")


def folder(sid: str = "") -> str:
    """The name of this session's own Drive folder: its platform id, safe for Drive.

    Args:
        sid: the Claude Code session id (when the environment holds no platform id).

    Returns:
        The id with every character but letters, digits, _ and - made -; "nosession" for none.
    """
    return re.sub(r"[^A-Za-z0-9_-]", "-", own_id(sid)).strip("-") or "nosession"


def clean(text: Any) -> str:
    """A title as the index keeps it: one line, no comma or quote (the index is a plain two-column CSV), at most MOST."""
    words = " ".join(re.sub(r"[,\"\r\n]", " ", str(text or "")).split())
    return words[:MOST].strip()


def keep_title(port: PlanStore, event: Any) -> bool:
    """After a get_session about this session: keep its title once (a new row when it changed).

    Args:
        port: the ledger port.
        event: the PostToolUse hook call (only a get_session whose answer shows this session's id with a title counts).

    Returns:
        True when a title was kept.
    """
    from harness.utils.sessions.registry import words  # the registry imports this module: not at load time
    if event.kind != "PostToolUse" or not str(event.tool or "").endswith("__get_session"):
        return False
    me = own_id(getattr(event, "session", ""))
    tops = [event.response] if not isinstance(event.response, str) else []
    tops += [o for text in words(event.response) for o in childcost.objects(text)]
    found = next((clean(d.get("title")) for top in tops for d in childcost.walk(top)
                  if d.get("id") == me and clean(d.get("title"))), "")
    if not found or found == title(port, me):
        return False
    port.write(lambda con, rec: con.execute(
        "INSERT INTO pl_notes (uid, kind, target, key, text, why, sid, at) VALUES (?, ?, 'session', ?, ?, '', ?, ?)",
        (uuid.uuid4().hex, TITLE, me, found, str(getattr(event, "session", "") or ""), int(time.time() * 1000))))
    return True


def title(port: PlanStore, pid: str) -> str:
    """The newest title kept for a platform id; "" when none is."""
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at DESC, rowid DESC LIMIT 1",
                     (TITLE, pid))
    return str(rows[0]["text"]) if rows else ""


def name(port: PlanStore, sid: str = "") -> str:
    """This session's name in the index: its app title when kept, else its platform id.

    Args:
        port: the ledger port.
        sid: the Claude Code session id.

    Returns:
        The name.
    """
    me = own_id(sid)
    return title(port, me) or me
