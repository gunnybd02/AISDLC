"""Home: the harness home's own clone, the one place the home's files (.claude/...) are committed: commit.agent_files
refuses them in any other clone (gear/translate/agent.py). A plan that changes harness files (mcp/actions/plan.root_of)
works in that clone; a child of the harness's own repository (utils/orchestra/work.take) only when its card changes
the home's files (needs_home): the harness code, harness/ at the root, commits in any checkout."""
from __future__ import annotations

import os
from collections.abc import Iterable
from typing import Optional

from harness.utils.git.facts import top
from harness.utils.git.run import GitError, git
from harness.utils.plan.item_checks import repo_key

HOME_ENV = "HARNESS_HOME"  # the harness home the server runs for (its .claude folder)
HOME_FILES = ".claude/"  # the home's own files: agent files, committed only in the home's clone
DOCS = ".claude/docs/"  # the only part of the home's files a card may change (utils/orchestra/card.py)


def needs_home(files: Iterable[str]) -> bool:
    """Whether files hold one of the home's own (.claude/...), which commit only in the home's clone.

    Args:
        files: paths from the repository root (a child's card change list).

    Returns:
        True when one is under .claude/; False for harness code (harness/...) and any other file.
    """
    return any(str(f).replace("\\", "/").removeprefix("./").startswith(HOME_FILES) for f in files)


def origin_of(folder: str) -> str:
    """The URL of the origin remote of the clone that holds folder.

    Args:
        folder: a folder in a clone.

    Returns:
        The URL; "" when the folder is in no clone or the clone has no origin.
    """
    try:
        return git(folder, "remote", "get-url", "origin").strip()
    except GitError:
        return ""


def clone_of(url: str, home_only: bool = False) -> Optional[str]:
    """The clone of a repository, found by URL: the first folder whose origin names the same owner and name. It looks
    in the current folder's clone first (a plan stays where it is presented), then the harness home's clone, then the
    current folder's direct subfolders (where a cloud session clones a repository: /home/user/<name>); home_only looks
    in the home's clone alone.

    Args:
        url: the repository URL (any form: https, .git, a token in it).
        home_only: look in the harness home's clone only (home_clone).

    Returns:
        The clone's root; None when no folder holds a clone of it (or the URL has no owner/name).
    """
    key = repo_key(url)
    if not key:
        return None
    home = os.environ.get(HOME_ENV, "").strip()
    folders = [home] if home else []
    if not home_only:
        here = os.getcwd()
        try:
            subs = sorted(e.path for e in os.scandir(here) if e.is_dir() and not e.name.startswith("."))
        except OSError:
            subs = []
        folders = [here, *folders, *subs]  # the current folder's clone first: a plan stays where it is presented
    seen: set[str] = set()
    for folder in folders:
        clone = top(folder)
        if clone and clone not in seen:
            seen.add(clone)
            if repo_key(origin_of(clone)) == key:
                return clone
    return None


def is_harness(folder: Optional[str]) -> bool:
    """Whether a folder is a clone of the harness's own repository: it holds the skill library, at harness/ or under
    .claude/ (the two layouts).

    Args:
        folder: a clone's root, or None.

    Returns:
        True when the library's folder is there.
    """
    return bool(folder) and any(os.path.isdir(os.path.join(str(folder), *p, "mcp", "skill_docs"))
                                for p in (("harness",), (".claude", "harness")))


def here_clone(urls: Iterable[str]) -> Optional[str]:
    """The clone of the current folder when its origin is one of urls.

    Args:
        urls: repository URLs (any form).

    Returns:
        The clone's root; None when the current folder is in no clone or its origin is none of urls.
    """
    clone = top(os.getcwd())
    keys = {repo_key(u) for u in urls} - {""}
    return clone if clone and repo_key(origin_of(clone)) in keys else None


def home_clone(urls: Iterable[str]) -> Optional[str]:
    """The harness home's clone when its origin is one of urls: the folder where harness files may be committed.

    Args:
        urls: repository URLs (any form: https, .git, a token in it).

    Returns:
        The clone's root; None when no home is set, the home is in no clone, or its origin is none of urls.
    """
    return next((c for c in (clone_of(u, home_only=True) for u in urls) if c), None)
