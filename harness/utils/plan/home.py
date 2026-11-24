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


def home_clone(urls: Iterable[str]) -> Optional[str]:
    """The harness home's clone when its origin is one of urls: the folder where harness files may be committed.

    Args:
        urls: repository URLs (any form: https, .git, a token in it).

    Returns:
        The clone's root; None when no home is set, the home is in no clone, or its origin is none of urls.
    """
    home = os.environ.get(HOME_ENV, "").strip()
    clone = top(home) if home else None
    origin = origin_of(clone) if clone else ""
    keys = {repo_key(u) for u in urls} - {""}  # a URL with no owner/name matches nothing
    return clone if repo_key(origin) in keys else None
