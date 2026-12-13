"""Releases (blue/green): sessions run a published copy of the harness code, state/live/<sha>/, never the work tree a
session edits; state/live/current names the one in force. A release is the harness folder (its blocks, entries, nets and
tests) as it stands, named by the sha of its content. Building writes the copy; publishing switches current, which only
the user's word allows (cli_live.py). Writing state/ is never a session's: the gates refuse it."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Optional

from harness.utils.shapes import PlanStore
from harness.utils import passes

CODE = ("harness",)


def anchor(home: str | Path) -> Path:
    """The anchor of a home: anchor.py beside its .claude folder, the one file Claude Code runs.

    Args:
        home: the harness home (the .claude folder).

    Returns:
        The path of anchor.py beside it (it may not exist).
    """
    return Path(home).resolve().parent / "anchor.py"


def holds_code(folder: str | Path) -> bool:
    """Whether a folder holds the harness code: harness/__init__.py is in it. A harness/ of leftovers does not count,
    such as the ignored __pycache__ folders a pull of the move leaves in an old .claude/harness/.

    Args:
        folder: any folder.

    Returns:
        True when <folder>/harness/__init__.py is a file.
    """
    return (Path(folder) / "harness" / "__init__.py").is_file()


def work_code(folder: str | Path) -> Path:
    """The code folder a home or a release stands for: the folder itself when it holds the code (a release, or a home
    of the old layout, .claude/harness/), else its parent when that holds it (the layout with harness/ at the
    repository root, .claude/ beside it). The one owner of where the work tree's code is.

    Args:
        folder: a harness home (.claude) or a release (state/live/<sha>).

    Returns:
        The folder holding harness/ (holds_code); the folder itself when neither holds it.
    """
    here = Path(folder)
    return here if holds_code(here) or not holds_code(here.parent) else here.parent


def home_of(code: str | Path) -> Path:
    """The home of a work tree's code folder: its .claude folder when one sits in it (harness/ at the repository
    root), else the folder itself (the old layout .claude/harness/, or a release run on its own).

    Args:
        code: the folder holding harness/.

    Returns:
        The home: state, config.
    """
    here = Path(code)
    return here / ".claude" if (here / ".claude").is_dir() else here


def entry_of(code: str | Path, name: str) -> Path:
    """An entry of a code folder: harness/entry/<name>.py (a release built before the entries moved: entry/).

    Args:
        code: a code folder (a release, or the home's work tree).
        name: the entry's name (hook, mcp_server, cli...).

    Returns:
        harness/entry/<name>.py when it is a file, else entry/<name>.py (which may not exist).
    """
    moved = Path(code) / "harness" / "entry" / f"{name}.py"
    return moved if moved.is_file() else Path(code) / "entry" / f"{name}.py"
SKIP = ("__pycache__",)
NEXT = "next"  # state/live/next: a built release that waits for a safe turn
ALLOW_LABEL, NO_LABEL = "Allow", "Deny"
QUESTION = re.compile("^Allow publishing harness release (?P<sha>[0-9a-f]{12})\\?$")


def code_files(code_dir: str | Path) -> Iterator[tuple[str, Path]]:
    """Every code file of a code folder: the files under CODE, __pycache__ left out, sorted per folder.

    Args:
        code_dir: the code folder (a home or a release; work_code finds where its harness/ is).

    Returns:
        An iterator of (path from the code folder with forward slashes, the file's path).
    """
    root = work_code(code_dir)
    for top in CODE:
        for path in sorted((root / top).rglob("*")):
            if path.is_file() and not any(part in SKIP for part in path.parts):
                yield path.relative_to(root).as_posix(), path


def stamp(code_dir: str | Path) -> str:
    """The sha (12 hex) of the code as it stands: every code file's path and bytes.

    Args:
        code_dir: the code folder (a home or a release).

    Returns:
        12 hex characters of the sha256.
    """
    h = hashlib.sha256()
    for rel, path in code_files(code_dir):
        h.update(rel.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()[:12]


def live_dir(home: str | Path) -> Path:
    """The folder of the releases of a home.

    Args:
        home: the harness home.

    Returns:
        <home>/state/live.
    """
    return Path(home) / "state" / "live"


def release_dir(home: str | Path, sha: str) -> Path:
    """The folder of one release.

    Args:
        home: the harness home.
        sha: the release's sha (stamp).

    Returns:
        <home>/state/live/<sha>.
    """
    return live_dir(home) / sha


def build(home: str | Path, source: Optional[str | Path] = None) -> str:
    """Copy the work tree's code of home, or of a source folder, into a release (once per sha); its sha.

    Args:
        home: the harness home whose releases folder gets the copy (its work tree is copied unless source is given).
        source: a folder holding harness/ to copy instead of the work tree (a copy of origin's main).

    Returns:
        The release's sha; the copy is made in a temp folder and renamed into place.
    """
    code = home if source is None else source
    sha = stamp(code)
    target = release_dir(home, sha)
    if not (target / "harness").is_dir():
        live_dir(home).mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=f".{sha}-", dir=live_dir(home)))
        for rel, path in code_files(code):
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, tmp / rel)
        if target.exists():
            shutil.rmtree(target)
        os.replace(tmp, target)
    return sha


def current(home: str | Path) -> Optional[str]:
    """The sha of the release in force, or None (no release yet, or one that is gone).

    Args:
        home: the harness home.

    Returns:
        The sha state/live/current names when that release is there, else None.
    """
    try:
        sha = (live_dir(home) / "current").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return sha if (release_dir(home, sha) / "harness").is_dir() else None


def publish(home: str | Path, sha: str) -> None:
    """Put the release sha in force (one atomic rename); the release it replaces becomes previous, the one the
    anchor's fallback goes back to.

    Args:
        home: the harness home.
        sha: the release to put in force.
    """
    running = current(home)
    if running and running != sha:
        write_live(home, "previous", running)
    write_live(home, "current", sha)


def write_live(home: str | Path, name: str, text: str) -> None:
    """Write one file of state/live/ in one atomic rename.

    Args:
        home: the harness home.
        name: the file (current, previous).
        text: its whole text.
    """
    tmp = live_dir(home) / f".{name}-{os.getpid()}"
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, live_dir(home) / name)


def read_live(home: str | Path, name: str) -> str:
    """The text of one file of state/live/, stripped.

    Args:
        home: the harness home.
        name: the file (next, main, owed...).

    Returns:
        Its text; "" when there is no such file.
    """
    try:
        return (live_dir(home) / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def drop_live(home: str | Path, name: str) -> None:
    """Delete one file of state/live/ (nothing when it is not there).

    Args:
        home: the harness home.
        name: the file.
    """
    (live_dir(home) / name).unlink(missing_ok=True)


def waiting(home: str | Path) -> Optional[str]:
    """The release prepared to go in force at a safe turn (state/live/next), when it is built and not in force yet.

    Args:
        home: the harness home.

    Returns:
        Its sha; None when none waits, it is gone, or it is the one in force.
    """
    sha = read_live(home, NEXT)
    if sha and sha != current(home) and (release_dir(home, sha) / "harness").is_dir():
        return sha
    return None


def wait_for(home: str | Path, sha: str) -> None:
    """Name a built release as the next one to put in force.

    Args:
        home: the harness home.
        sha: a release built under state/live/.
    """
    live_dir(home).mkdir(parents=True, exist_ok=True)
    write_live(home, NEXT, sha)


def previous(home: str | Path) -> Optional[str]:
    """The release that was in force before the current one, when it is still there; else None.

    Args:
        home: the harness home.

    Returns:
        The sha state/live/previous names when that release is there, else None.
    """
    try:
        sha = (live_dir(home) / "previous").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return sha if sha and (release_dir(home, sha) / "harness").is_dir() else None


def bad(home: str | Path) -> set[str]:
    """The releases the anchor's fallback left (state/live/bad, one sha a line): never put in force by an update.

    Args:
        home: the harness home.

    Returns:
        The set of their shas; empty when there is none.
    """
    try:
        text = (live_dir(home) / "bad").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.strip() for line in text.splitlines() if line.strip()}


def accepts(port: PlanStore, answers: dict[str, str]) -> list[str]:
    """Keep the user's Allow to a publish form as a one-use pass of exactly that sha (cli_live.py spends it).

    Args:
        port: the harness ledger (plans, tickets, audit rows).
        answers: {form question: the label the user chose} of an AskUserQuestion call.

    Returns:
        One GATE note per publish question answered Allow; [] when none was.
    """
    notes = []
    for q, label in (answers or {}).items():
        m = QUESTION.match(str(q))
        if m and str(label).strip() == ALLOW_LABEL:
            port.write(lambda con, rec, sha=m["sha"]: passes.grant(con, f"live-publish:{sha}"))
            notes.append(f"GATE: the user allows publishing release {m['sha']}; run live publish again, once.")
    return notes
