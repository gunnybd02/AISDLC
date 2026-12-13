"""Bring the clone a harness home lives in up to its origin's main (live update, engine/cli_live.py): fast-forward
only, never over local changes or files git does not track under harness/, never off main. It changes the work tree
only; the clone is then exactly origin's main, which live update may put in force (the merge was the user's word)."""
from __future__ import annotations

import io
import shutil
import tarfile
from pathlib import Path
from typing import Optional

from harness.utils.gateway.release import work_code
from harness.utils.git.run import GitError, git, run_git

BRANCH = "main"


class PullError(ValueError):
    """The home's clone cannot be brought up to origin's main safely; the message says why."""


class Blocked(PullError):
    """The clone is off main, has a change of its own or a loose file: it cannot be fast-forwarded, and is left alone."""


def clone_root(home: str | Path) -> str:
    """The top folder of the git clone the home is in; PullError when it is in none.

    Args:
        home: the harness home (a folder inside the clone).

    Returns:
        The clone's top folder.

    Raises:
        PullError: the home is in no git clone.
    """
    try:
        return git(home, "rev-parse", "--show-toplevel").strip()
    except GitError as e:
        raise PullError(f"the harness home is not in a git clone: {e}") from e


def fast_forward(home: str | Path, timeout: float = 120) -> tuple[str, str]:
    """(the commit before, the commit after) of the home's clone, brought to origin's main; PullError with why when it
    cannot be done safely.

    Args:
        home: the harness home (a folder inside the clone).
        timeout: the seconds each of git fetch and git merge may take.

    Returns:
        (the sha of HEAD before, the sha of HEAD after); the same twice when there was nothing to bring.

    Raises:
        PullError: no clone, not on main, local changes, files git does not track under harness/, or the fetch or
            the fast-forward fails.
    """
    root = clone_root(home)
    try:
        branch = git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
        changed = git(root, "status", "--porcelain", "--untracked-files=no").strip()
        loose = git(root, "status", "--porcelain", "--untracked-files=all", "--",
                    str(work_code(Path(home).resolve()) / "harness")).strip()
        before = git(root, "rev-parse", "HEAD").strip()
    except GitError as e:
        raise PullError(str(e)) from e
    if branch != BRANCH:
        raise Blocked(f"the harness clone is on {branch}, not {BRANCH}: update it by hand")
    if changed:
        raise Blocked("the harness clone has local changes, which an update would mix in: "
                      + ", ".join(line[3:] for line in changed.splitlines()[:5]))
    loose = "\n".join(line for line in loose.splitlines() if line.startswith("??"))
    if loose:
        raise Blocked("the harness clone has files git does not track under harness/, which a release would take "
                      "in: " + ", ".join(line[3:] for line in loose.splitlines()[:5]))
    for words in (["fetch", "-q", "origin", BRANCH], ["merge", "-q", "--ff-only", "FETCH_HEAD"]):
        code, out = run_git(root, words, timeout)
        if code != 0:
            raise PullError(f"git {' '.join(words)}: {out.strip() or f'exit {code}'}")
    return before, git(root, "rev-parse", "HEAD").strip()


def incoming(home: str | Path, timeout: float = 120) -> tuple[str, Path]:
    """Fetch origin's main and export its harness folder to <home>/state/incoming/<sha12>/harness, a copy a release can
    be built from; the clone, its branch and its files are not touched. An older copy is cleared first.

    Args:
        home: the harness home (a folder inside the clone).
        timeout: the seconds the fetch may take.

    Returns:
        (the sha of origin's main, the folder that holds harness/ of that sha).

    Raises:
        PullError: no clone, the fetch fails, or main holds no harness folder.
    """
    root = clone_root(home)
    code, out = run_git(root, ["fetch", "-q", "origin", BRANCH], timeout)
    if code != 0:
        raise PullError(f"git fetch origin {BRANCH}: {out.strip() or f'exit {code}'}")
    try:
        sha = git(root, "rev-parse", "FETCH_HEAD").strip()
        rel = (work_code(Path(home).resolve()) / "harness").relative_to(Path(root).resolve()).as_posix()
        data = git(root, "archive", "--format=tar", "FETCH_HEAD", "--", rel, binary=True)
    except (GitError, ValueError) as e:
        raise PullError(f"main holds no harness folder to take: {e}") from e
    base = Path(home) / "state" / "incoming"
    shutil.rmtree(base, ignore_errors=True)
    target = base / sha[:12]
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        members = []
        for m in tar.getmembers():
            if m.name.rstrip("/") == rel:
                continue
            m.name = "harness/" + m.name[len(rel) + 1:]
            members.append(m)
        tar.extractall(target, members=members, filter="data")
    return sha, target


def drop_incoming(source: Optional[Path]) -> None:
    """Delete an exported copy once the release is built from it.

    Args:
        source: the folder incoming gave, or None (nothing to delete).
    """
    if source is not None:
        shutil.rmtree(Path(source).parent, ignore_errors=True)


def bring(home: str | Path) -> tuple[str, str, Optional[Path]]:
    """Origin's main for the home: the clone fast-forwarded when it can be, else a copy exported beside it.

    Args:
        home: the harness home (a folder inside the clone).

    Returns:
        (HEAD of the clone before, the sha of main now, None when the clone holds main, else the exported copy's
        folder: the clone is off main, has a change of its own or a loose file, and is left as it is).

    Raises:
        PullError: no clone, or the fetch fails.
    """
    try:
        before, after = fast_forward(home)
        return before, after, None
    except Blocked:
        pass
    before = git(clone_root(home), "rev-parse", "HEAD").strip()
    sha, source = incoming(home)
    return before, sha, source
