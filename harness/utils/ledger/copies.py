"""Copies: the one owner of making a ledger copy for the store (a slice: this plan's rows, or a session's new rows;
utils/ledger/export.py) and the one Google Drive call that uploads it into its folder of the project tree
(utils/ledger/layout.py). The harness cannot call Drive; the model makes the call these words give, and the hook reads
Drive's answer (store.uploaded). The ledger export action, the close of an orchestra plan (utils/orchestra/land.py) and
the turn-end hold of the Stop hook (turn_end) make their copy here."""
from __future__ import annotations

import os
from pathlib import Path

from harness.utils.git.branches import current
from harness.utils.git.facts import top
from harness.utils.ledger import layout, places, replies, store, usage
from harness.utils.forge import fill
from harness.utils.ledger.export import FOLDER, kept_call, snapshot, upload_call
from harness.utils.orchestra import crew
from harness.utils.shapes import PlanStore

def where(folder: str | Path) -> dict[str, str]:
    """{repo, branch} of the folder a copy is asked from, for the copy's record; {} outside a repository.

    Args:
        folder: the folder the copy is asked from.

    Returns:
        {"repo": the repository's name (places.repo_name: its origin's, plan 214), "branch": its current branch or ""};
        {} outside a repository or when git cannot tell.
    """
    try:
        repo = top(folder)
        return {"repo": places.repo_name(repo), "branch": current(repo) or ""} if repo else {}
    except Exception:
        return {}


def make(port: PlanStore, sid: str, reason: str, into: str | Path, folder: str = "") -> str:
    """Make a copy of the ledger in <into>/.harness-export/ and say the one Drive call that uploads it, with its short
    name, into its folder of the project tree: its child's, its plan's or its project's (layout.scope_path); first the
    calls that find or make that folder when no Drive answer showed it yet.

    Args:
        port: the ledger port (its path, its tickets and notes).
        sid: the session the copy is made for ("" for none).
        reason: why (store.REASONS).
        into: a folder of the session's working folder (the Drive tool reads only from there).
        folder: the store's Drive folder; "" for the one set (store.folder()).

    Returns:
        The words that name the copy and its upload call.

    Raises:
        LedgerError: the copy cannot be made.
    """
    folder = folder or store.folder()
    into = places.working_folder(port, sid, into)  # the Drive tool reads only from the session's working folder
    ticket = port.ticket(sid) if sid else None
    at = where(into)
    scope, path = layout.scope_path(ticket, reason, at.get("repo", ""), sid)
    since = layout.since_of(port, ticket, scope)  # a slice: this plan's rows, or a session's new rows
    record = store.begin(port, sid, reason, {**at, **({"since": since} if since else {})}, tag=crew.store_tag(ticket),
                         name=lambda seq, ms: layout.short_name(scope, reason, ms, seq))
    if sid:  # a copy made mid-turn holds the session's tokens up to now: its transcript is read before the copy
        port.write(lambda con, rec: usage.read_session(con, sid))
    copy = snapshot(port.path, Path(into) / FOLDER, record, since)
    named = {**copy, "title": record["name"]}  # its short Drive name; the local file keeps the long one
    if folder != store.folder():  # a folder given by hand: its tree is not known
        parent, place = folder, None
    else:
        parent, place = {"storePath": path}, layout.path_words(port, sid, path)
    if not sid:  # no session to keep the call for: the whole call is said
        return upload_call(named, folder, place=place)
    tag = fill.keep(port, sid, "create_file", kept_call(named, parent))  # the harness keeps the whole call
    return upload_call(named, folder, place=place, tag=tag)


def turn_end(port: PlanStore, sid: str, into: str) -> str:
    """The copy a turn's end is held for, made by the hook so the model only uploads it. The hold comes once for the
    same work (store.owed and store.asked), so one hold makes one copy. The turn's final reply is kept first, so the
    copy holds it (plan 212).

    Args:
        port: the ledger port.
        sid: the session.
        into: the session's working folder.

    Returns:
        The copy and its upload call; "" when into is no folder (the model then exports by hand).

    Raises:
        LedgerError: the copy cannot be made.
    """
    places.keep_working(port, sid, into)
    if sid:
        port.write(lambda con, rec: replies.read_session(con, sid))
    return make(port, sid, "turn-end", into) if into and os.path.isdir(into) else ""
