"""GitView: the git facts of the git rules (gear/detect/git.py), each read only when a command needs it: the branch a
repository is on, whether a branch is protected, what a push would send, whether a repository is the home.
ports.py imports it back, so `from harness.assemble.engine.ports import GitView` keeps working."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Optional

from harness.utils.forge.protection import ask_github, protected_names
from harness.utils.git.branches import current, is_protected
from harness.utils.git.facts import top, unpushed_files
from harness.utils.plan.files import key
from harness.utils.shapes import PlanStore


class GitView:
    """The git facts of the git rules (gear/detect/git.py), each read only when a command needs it: the branch a
    repository is on, whether a branch is protected, what a push would send, whether a repository is the home."""

    def __init__(self, claude_dir: str | Path, protected: Iterable[str], port: Optional[PlanStore] = None,
                 ask: Optional[Callable[[str], list[str]]] = None) -> None:
        """Keep the home, the protected branches, and how the forge is asked.

        Args:
            claude_dir: the home, the .claude folder of the harness.
            protected: the protected branch names or fnmatch patterns (main and master among them).
            port: the ledger, where the forge's answers are kept; None asks no forge.
            ask: ask(slug) -> the names the forge protects (GitHub by default).
        """
        self.claude_dir, self.patterns, self.port = Path(claude_dir), tuple(protected), port
        self.ask, self.forge = ask or ask_github, {}

    def plus(self, patterns: Iterable[str]) -> GitView:
        """The same view with more protected names (the bases of the plan in force); it shares the forge's answers.

        Args:
            patterns: the names or patterns to add.

        Returns:
            A GitView.
        """
        view = GitView(self.claude_dir, self.patterns + tuple(p for p in patterns if p not in self.patterns),
                       self.port, self.ask)
        view.forge = self.forge
        return view

    def branch_of(self, repo: str) -> str:
        """The branch the repository is on.

        Args:
            repo: a folder.

        Returns:
            The branch, or "" (detached, no repository, or no such folder).
        """
        return current(repo) if Path(repo).is_dir() else ""

    def protected(self, branch: str, repo: str = "") -> bool:
        """Whether the branch is protected: a name or pattern of the view, or a branch the forge protects in repo
        (asked once per hook call and repository).

        Args:
            branch: the branch name.
            repo: the repository the branch is in; "" asks no forge.

        Returns:
            True when a protected name or pattern matches it.
        """
        if repo and self.port is not None and repo not in self.forge:
            self.forge[repo] = tuple(protected_names(repo, self.port, self.ask))
        return is_protected(branch, self.patterns + (self.forge.get(repo, ()) if repo else ()))

    def unpushed(self, repo: str, remote: str, source: str) -> list[str]:
        """What a push of source to remote would send.

        Args:
            repo: the repository.
            remote: the remote pushed to.
            source: the ref pushed.

        Returns:
            The paths its commits change that no ref of remote holds yet; [] when repo is no folder.
        """
        return unpushed_files(repo, remote, source) if Path(repo).is_dir() else []

    def is_home(self, repo: str) -> bool:
        """Whether repo is the home, the repository that holds the harness.

        Args:
            repo: a folder.

        Returns:
            True when repo is in the git repository of the home.
        """
        home = top(self.claude_dir)
        here = top(repo) if Path(repo).is_dir() else None
        return bool(home and here) and key(home) == key(here)
