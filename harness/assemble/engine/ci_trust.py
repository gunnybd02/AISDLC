"""Whether the project's own CI already vouches for the code a clone stands on, so main's release needs no local doctor.

Trusted only when every check of the clone's exact commit is green, the clone has no change of its own, and its origin
is a web address of a repository; anything else (running, red, unreadable, no network, a local origin) is not trusted
and the caller runs the doctor as before."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional

from harness.utils.git.github import call, repo_key
from harness.utils.git.pull import clone_root
from harness.utils.git.run import git
from harness.utils.orchestra.doorbell import GREEN, ci_state


def ci_green(home: str | Path, github: Optional[Callable[..., Any]] = None, sha: str = "") -> bool:
    """Whether CI is green on one commit: the clone's own HEAD (the clone must be clean), or the given sha.

    Args:
        home: the home, the .claude folder of the harness's clone.
        github: call(method, path, fields?) -> the JSON answer; the gh call by default (tests give their own).
        sha: a commit of origin's main to ask about (a release built from a copy of it); empty: the clone's HEAD.

    Returns:
        True only when the origin is a web address, the clone has no change to a tracked file (not asked with a sha),
        and the commit's checks are all green; False on anything else, an error included.
    """
    try:
        root = clone_root(home)
        origin = git(root, "remote", "get-url", "origin").strip()
        repo = repo_key(origin)
        if not origin.startswith("http") or not repo:
            return False
        if not sha and git(root, "status", "--porcelain", "--untracked-files=no").strip():
            return False
        state, _ = ci_state(github or call, repo, sha or git(root, "rev-parse", "HEAD").strip())
    except Exception:  # no network, no gh, no git: not trusted, never an error
        return False
    return state == GREEN
