"""Home: the harness home's own clone, the one place harness files (.claude/...) are committed: commit.agent_files
refuses them in any other clone (gear/translate/agent.py). A plan that changes harness files (mcp/actions/plan.root_of)
and a child of the harness's own repository (utils/orchestra/work.take) both work in that clone."""
from __future__ import annotations

import os
from collections.abc import Iterable
from typing import Optional

from harness.utils.git.facts import top
from harness.utils.git.run import GitError, git
from harness.utils.plan.item_checks import repo_key

HOME_ENV = "HARNESS_HOME"  # the harness home the server runs for (its .claude folder)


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
