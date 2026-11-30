"""Undo (plan 199): delete the files a session made outside its plan. The refusals plan.outside_after and stop.outside
ask to undo such a change ("delete a file it made"), and the gate refuses that delete as a write outside the plan, so
the harness does it itself (the action plan.undo), only for files it can prove are the session's own leftovers:
- the file is in the repository of the plan's root, and that repository does not track it (not in its index);
- the plan does not name it (a plan file is changed in a step, not undone);
- its content now is one this session wrote (utils/ledger/writes.py: a command checked after it ran records each file
  it made, as the .pyc files a test run leaves).
Every path is checked first: one refused path deletes nothing. Then each file is deleted, and the __pycache__ folders
left empty are removed. A tracked file the session changed is not restored here."""
from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

from harness.utils.git.run import git
from harness.utils.ledger.writes import content_hash, real
from harness.utils.plan.files import allows, relative
from harness.utils.shapes import ApprovedPlan
from harness.utils.shell.after import top_of

CACHE = "__pycache__"


class UndoError(ValueError):
    """An undo refused: the message names each path refused and why; nothing was deleted."""


def tracked(top: str, full: str) -> bool:
    """Whether the repository tracks a file (it is in its index).

    Args:
        top: the repository's top folder.
        full: the file's real path, inside top.

    Returns:
        True when the index holds it.
    """
    rel = (relative(full, top) or "").replace("\\", "/")
    return bool(str(git(top, "ls-files", "--", rel)).strip())


def reason(plan: ApprovedPlan, top: str, written: dict[str, set[str]], full: str) -> str:
    """Why one file may not be undone.

    Args:
        plan: the session's approved plan (its root, files, tests and grants).
        top: the top folder of the plan root's repository.
        written: {real path: the hashes of every content the session wrote} (utils/ledger/writes.written).
        full: the file's real path.

    Returns:
        The reason; "" when it is the session's own leftover outside the plan.
    """
    if relative(full, top) is None:
        return "not in the plan's repository"
    if not os.path.isfile(full):
        return "no such file"
    rel = relative(full, real(plan["root"]))
    if rel is not None and allows(plan, rel):
        return "a file of the plan: change it in a step"
    if tracked(top, full):
        return "the repository tracks it: restore it, do not delete it"
    if content_hash(full) not in written.get(full, set()):
        return "its content is not one this session wrote"
    return ""


def check(plan: ApprovedPlan, written: dict[str, set[str]], paths: Iterable[str]) -> list[str]:
    """The files to delete, each checked before any is deleted.

    Args:
        plan: the session's approved plan.
        written: the session's own writes (utils/ledger/writes.written).
        paths: the files, from the plan's root or absolute.

    Returns:
        Their real paths, each once, in the order given.

    Raises:
        UndoError: no path, the plan's root is in no repository, or a path is refused (each one named).
    """
    top = top_of(plan["root"])
    if not top:
        raise UndoError("the plan's root is in no repository: nothing to undo")
    out, refused = [], []
    for given in paths:
        full = real(given if os.path.isabs(given) else os.path.join(plan["root"], given))
        why = reason(plan, real(top), written, full)
        if why:
            refused.append(f"{given} ({why})")
        elif full not in out:
            out.append(full)
    if refused:
        raise UndoError("nothing was deleted: " + "; ".join(refused))
    if not out:
        raise UndoError("name the files to delete")
    return out


def undo(plan: ApprovedPlan, written: dict[str, set[str]], paths: Iterable[str]) -> list[str]:
    """Delete the files the session made outside its plan (check first), then the __pycache__ folders left empty.

    Args:
        plan: the session's approved plan.
        written: the session's own writes.
        paths: the files, from the plan's root or absolute.

    Returns:
        The real paths deleted.

    Raises:
        UndoError: as check; nothing is deleted then.
    """
    files = check(plan, written, paths)
    for full in files:
        os.remove(full)
    for full in files:
        folder = Path(full).parent
        if folder.name == CACHE and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return files
