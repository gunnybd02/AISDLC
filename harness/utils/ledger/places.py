"""Places: where a ledger copy or a ticket goes, on this machine and in the store.

- The harness project: the name of the repository the harness itself lives in. A copy made from a folder with no
  repository goes to <harness project>/sessions/, never to a folder named "project".
- The working folder: the session's own folder. The Drive tool reads a file by reference only from there, so a copy,
  a ticket file and the plan-close copy are written there, also when the action runs from the clone (its process folder
  is then the clone, not the session's folder). Hooks see the session's folder (event.cwd) and keep it (store.working
  rows); the store says which one it used and refuses one the Drive tool cannot read."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING

from harness.utils.git.facts import top
from harness.utils.git.run import git
from harness.utils.ledger.db import LedgerError
from harness.utils.shapes import PlanStore

if TYPE_CHECKING:
    from harness.utils.contracts import Event

WORKING = "store.working"  # key = a session, text = its working folder (store imports this module: not the reverse)

LAST = "project"  # the old name of a project nothing named (layout.project_of with no repository)


def repo_name(root: str | Path) -> str:
    """A repository's name: the last part of its origin's URL without .git, so a clone in a folder named otherwise (the
    cloud's home ~/.harness is AISDLC) keeps its repository's name (plan 214); the folder's name with no origin.

    Args:
        root: the repository's top folder.

    Returns:
        The name.
    """
    try:
        url = str(git(str(root), "remote", "get-url", "origin")).strip()
    except Exception:
        url = ""
    name = url.rstrip("/").replace(":", "/").split("/")[-1] if url else ""
    name = name[:-4] if name.endswith(".git") else name
    return name or Path(root).name


def harness_project() -> str:
    """The harness project's name: the name of the repository this code lives in.

    Returns:
        The repository's name (repo_name), e.g. AISDLC; the folder holding harness/ when git cannot tell.
    """
    here = Path(__file__).resolve().parents[3]
    try:
        root = top(here)
    except Exception:
        root = ""
    return (repo_name(root) if root else Path(here).name) or "AISDLC"


def project(repo: str = "") -> str:
    """The project folder's name for a copy asked from a repository: the repository's name, else the harness project.

    Args:
        repo: the repository's folder name; "" when the copy is asked from a folder with no repository.

    Returns:
        The name; never "project".
    """
    name = str(repo or "").strip()
    return name if name and name != LAST else harness_project()


def keep_working(port: PlanStore, sid: str, folder: str) -> None:
    """Keep the working folder a hook saw for a session (store.working), when it is a folder and not kept yet. A folder
    inside the one kept does not replace it (plan 150): a cd into a subfolder, such as harness/, must not move where the
    session's copies and ticket files are written; a folder outside it still does.

    Args:
        port: the harness ledger.
        sid: the session.
        folder: the folder (event.cwd).
    """
    here = os.path.realpath(folder) if folder and os.path.isdir(folder) else ""
    kept = working(port, sid) if here and sid else ""
    if here and sid and kept != here and not (kept and os.path.isdir(kept) and inside(here, kept)):
        from harness.utils.ledger.store import note
        port.write(lambda con, rec: note(con, WORKING, "cwd", sid, here, sid, int(time.time() * 1000)))


def working(port: PlanStore, sid: str) -> str:
    """The newest working folder kept for a session.

    Args:
        port: the harness ledger.
        sid: the session.

    Returns:
        The folder; "" when no hook saw one.
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? AND key = ? ORDER BY at DESC, rowid DESC LIMIT 1",
                     (WORKING, str(sid))) if sid else []
    return rows[0]["text"] if rows else ""


def inside(path: str | Path, base: str | Path) -> bool:
    """Whether a path is the folder base or under it."""
    return Path(os.path.realpath(path)).is_relative_to(os.path.realpath(base))


def working_folder(port: PlanStore, sid: str, into: str | Path) -> Path:
    """The folder a copy or a ticket file is written into: the session's working folder. An action that runs from the
    clone gives its own folder (the process folder) as into: when that is outside the session's folder, the session's
    folder is used. A folder the Drive tool cannot read (not a folder, or outside the session's folder, when that is
    known) is refused.

    Args:
        port: the harness ledger.
        sid: the session.
        into: the folder asked for.

    Returns:
        The folder to write into.

    Raises:
        LedgerError: it is not a folder, or the Drive tool could not read a file there.
    """
    base, asked = working(port, sid), Path(into)
    if base and os.path.isdir(base) and not inside(asked, base):
        if os.path.realpath(asked) != os.path.realpath(os.getcwd()):
            raise LedgerError(f"the Drive tool reads files only from the session's working folder {base}; {asked} is "
                              "outside it: use a folder inside it")
        asked = Path(base)
    if not asked.is_dir():
        raise LedgerError(f"into is a folder of this session's working folder; {asked} is not a folder")
    return asked


def latest(port: PlanStore) -> str:
    """The working folder kept most recently, for the store's status.

    Args:
        port: the harness ledger.

    Returns:
        The folder; "none kept yet" when no hook saw one.
    """
    rows = port.rows("SELECT text FROM pl_notes WHERE kind = ? ORDER BY at DESC, rowid DESC LIMIT 1", (WORKING,))
    return rows[0]["text"] if rows else "none kept yet"


def keep_path(port: PlanStore, event: "Event", path: list[str]) -> None:
    """Keep the ids of the store folders on the child's path that a Drive answer shows (store.folder rows), so the
    child's own copy goes to them: the plan folder's parent is the project folder, and each level is kept under the
    one before. A folder already kept is not kept again, so no second project folder is ever asked for.

    Args:
        port: the ledger port.
        event: the PostToolUse hook call of an MCP tool.
        path: the child's folder in the store, from the project down (the brief's store path).
    """
    from harness.utils.ledger import layout  # layout imports this module
    from harness.utils.ledger.store import FOLDER, FOLDER_MIME, folder, folder_entries, note
    root = folder()
    if not root or len(path) < 2:
        return
    if event.session and event.cwd:
        keep_working(port, event.session, event.cwd)
    named = re.search(r"parentId\s*=\s*\\*'([A-Za-z0-9_-]{10,})", json.dumps(event.input or {}))
    at = int(time.time() * 1000)
    for entry in folder_entries(event.response):
        name, parents = str(entry.get("title") or entry.get("name")), entry.get("parents")
        if entry.get("mimeType") != FOLDER_MIME or name not in path[1:]:
            continue
        parent = str(entry.get("parentId") or (parents[0] if isinstance(parents, list) and parents else "")
                     or (named.group(1) if named else ""))
        level = path.index(name, 1)
        if level == 1 and parent and parent != root and not layout.folder_id(port, path[0], root):
            port.write(lambda con, rec: note(con, FOLDER, path[0], root, parent, event.session, at))
        want = layout.held_path(port, path[:level])
        if want[1] == level and want[0] == parent and not layout.folder_id(port, name, parent):
            port.write(lambda con, rec: note(con, FOLDER, name, parent, str(entry["id"]), event.session, at))


