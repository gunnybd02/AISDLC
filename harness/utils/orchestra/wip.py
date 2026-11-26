"""Wip: a child's unfinished work goes onto its branch when it asks a question (plan 116, card wipsave).

The files a child changed in its card are committed in the question's signal commit, with no verify: a fresh session
of the child takes the branch with them, and its first step_done commits on top. A changed file outside the card is
never committed; the question's comment names it. The commit rules judge the files as they judge any commit (talk.signal).
"""
from __future__ import annotations

from typing import Any

from harness.utils.git.run import git
from harness.utils.plan.files import is_test


def unit_prefix(role: dict[str, Any]) -> str:
    """The unit's folder from the repository root, with a trailing slash; "" for the home unit (the repository itself).

    Args:
        role: the child's role (unit.path).

    Returns:
        The prefix ("services/api/") or "".
    """
    unit = str((role.get("unit") or {}).get("path") or ".").replace("\\", "/").strip("/")
    return "" if unit in ("", ".") else f"{unit}/"


def changed(repo: str) -> list[str]:
    """The paths changed, added or untracked in the work tree, from the repository root (ignored files are not listed).

    Args:
        repo: the repository's root.

    Returns:
        The paths, unsorted, each once.
    """
    out = []
    for line in git(repo, "status", "--porcelain", "-uall").splitlines():
        path = line[3:].strip()
        if " -> " in path:  # a rename: the new path is the one to commit
            path = path.split(" -> ", 1)[1]
        path = path.strip('"')
        if path and path not in out:
            out.append(path)
    return out


def card_paths(role: dict[str, Any]) -> list[str]:
    """The card's files as paths from the repository root: its change list, from the unit's folder.

    Args:
        role: the child's role (card.change, unit.path).

    Returns:
        The paths, forward slashes, without a leading slash.
    """
    prefix = unit_prefix(role)
    return [prefix + str(p).replace("\\", "/").lstrip("/") for p in (role.get("card") or {}).get("change") or []]


def own_test(path: str, role: dict[str, Any]) -> bool:
    """Whether a path from the repository root is a test file of the child's unit (files.is_test, from its folder).

    Args:
        path: the path from the repository root.
        role: the child's role (unit.path).

    Returns:
        True for a test file inside the unit's folder; False otherwise.
    """
    prefix = unit_prefix(role)
    if prefix and not path.startswith(prefix):
        return False
    return is_test(path[len(prefix):])


def split(repo: str, role: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The changed files of a child split by its card: the card's own files and the test files of its unit (a child
    may write and commit any test file of its unit), and every other changed file.

    Args:
        repo: the child's clone.
        role: the child's role.

    Returns:
        (inside, outside), both sorted, from the repository root.
    """
    card = set(card_paths(role))
    inside, outside = [], []
    for path in sorted(changed(repo)):
        (inside if path in card or own_test(path, role) else outside).append(path)
    return inside, outside


def outside_text(outside: list[str]) -> str:
    """The words of a question's comment that name the changed files it did not commit (outside the card).

    Args:
        outside: the paths, from the repository root.

    Returns:
        One sentence; "" when there is no such file.
    """
    if not outside:
        return ""
    return ("Not committed, outside your card: " + ", ".join(outside) + ". The orchestrator decides what becomes of them.")
