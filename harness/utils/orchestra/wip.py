"""Wip: a child's unfinished work goes onto its branch when it asks a question (plan 116, card wipsave).

The files a child changed in its card are committed in the question's signal commit, with no verify: a fresh session
of the child takes the branch with them, and its first step_done commits on top. A changed file outside the card is
never committed; the question's comment names it. The commit rules judge the files as they judge any commit (talk.signal).
"""
from __future__ import annotations

from typing import Any

from harness.utils.git.run import git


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
    unit = str((role.get("unit") or {}).get("path") or ".").replace("\\", "/").strip("/")
    prefix = "" if unit in ("", ".") else f"{unit}/"
    return [prefix + str(p).replace("\\", "/").lstrip("/") for p in (role.get("card") or {}).get("change") or []]


def split(repo: str, role: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The changed files of a child split by its card: the card's own, and every other changed file.

    Args:
        repo: the child's clone.
        role: the child's role.

    Returns:
        (inside, outside), both sorted, from the repository root.
    """
    card = set(card_paths(role))
    inside = sorted(p for p in changed(repo) if p in card)
    outside = sorted(p for p in changed(repo) if p not in card)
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
