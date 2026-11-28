"""The cloud host of the sessions block: the one owner of the platform's session calls (mcp__claude-code-remote__*).
Harness code never makes a call itself; each function here gives the call the model makes, and the hook records its
answer in the registry (utils/sessions/registry.py). A call that names a session the registry does not know, or an
empty text, is refused (CloudError), as is the archive of a child of this session's delegated plan that still runs."""
from __future__ import annotations

import json
import re
from typing import Any

from harness.utils.forge import fill, sessions
from harness.utils.orchestra import crew
from harness.utils.sessions import registry
from harness.utils.shapes import PlanStore

SERVER = "mcp__claude-code-remote__"
CREATE, MESSAGE, ARCHIVE, LIST, GET = (SERVER + n for n in
                                       ("create_session", "send_message", "archive_session", "list_sessions", "get_session"))
SID = re.compile(r"^session_[A-Za-z0-9]{8,64}$")


class CloudError(Exception):
    """A refusal of a session call; the message says the way."""


def create_call(brief: str, title: str, model: str = "", plan: Any = "") -> dict[str, Any]:
    """The create_session arguments for a new session: its brief, title, tags and model (Sonnet when none is given;
    a model type such as opus is read as its id). Another model than the default still asks the user in a form
    (utils/forge/sessions.py): the gate is the same as for any create_session call.

    Raises:
        CloudError: no brief or no title.
    """
    if not str(brief or "").strip() or not str(title or "").strip():
        raise CloudError("give a brief and a title for the new session")
    kind = str(model or "").strip()
    chosen = (sessions.model_id(kind) or kind) if kind else sessions.DEFAULT_MODEL
    return {"title": " ".join(str(title).split())[:120], "prompt": str(brief), "model": chosen,
            "tags": ["sessions"] + ([f"plan:{plan}"] if str(plan or "").strip() else [])}


def start(port: PlanStore, sid: str, brief: str, title: str, model: str = "", plan: Any = "") -> str:
    """The answer of sessions.start: the short create_session call (the harness keeps its whole brief, fill)."""
    call = create_call(brief, title, model, plan)
    short = {"title": call["title"], "prompt": fill.keep(port, sid, "create_session", call)}
    form = "" if sessions.free(call["model"]) else (
        f" It opens on {call['model']}, not the default: the user's Allow in a form comes first.")
    return (f"Open the session with {CREATE} and these arguments, exactly: the harness puts the whole call in place of "
            f"the fill tag; the hook records the new session from the answer.{form}\n"
            + json.dumps(short, ensure_ascii=False, indent=1))


def message(port: PlanStore, target: str, text: str) -> str:
    """The answer of sessions.message: the send_message call to a session the registry knows.

    Raises:
        CloudError: an empty text, or a session the registry does not know.
    """
    words = str(text or "").strip()
    if not words:
        raise CloudError("give the text to send; an empty message is refused")
    if not registry.known(port, target):
        raise CloudError(f"the registry knows no session {target!r}: run('sessions', 'list') and refresh it first")
    return (f"Send it with {MESSAGE} and these arguments: "
            + json.dumps({"session_id": target, "message": words}, ensure_ascii=False))


def running_child(ticket: Any, target: str) -> str:
    """The name of a child of the delegated plan in force that runs in the session, else ''."""
    if not ticket:
        return ""
    team = ticket.get("crew") or {}
    return next((n for n in crew.running(ticket) if (team.get(n) or {}).get("sid") == target), "")


def close(ticket: Any, target: str) -> str:
    """The answer of sessions.close: the archive_session call.

    Raises:
        CloudError: no platform session id, or a child of this session's delegated plan that still runs.
    """
    if not SID.match(str(target or "")):
        raise CloudError(f"{target!r} is no platform session id (session_...)")
    child = running_child(ticket, target)
    if child:
        raise CloudError(f"{child} of the delegated plan still runs in {target}: wait for its handback or forget it, "
                         "then close")
    return f"Archive it with {ARCHIVE} and these arguments: " + json.dumps({"session_id": target})


def refresh(target: str = "") -> str:
    """The get_session call of one session, or the list_sessions call (children of this session)."""
    return f"{GET} " + json.dumps({"session_id": target}) if target else f"{LIST} " + json.dumps({"children": True})
