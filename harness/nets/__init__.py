"""The nets: each module checks one rule over the .claude tree, `check(claude_dir) -> [problem lines]`. The doctor runs
them all; one problem is an ERROR.

Two places are not read, and only these two: `state/` (the private DB, not in git) and `project/behaviors.json` (the
old harness's record of the tests here, until the cutover)."""
from __future__ import annotations

import ast
import functools
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Optional

EXPORT = ".harness-export"  # the harness's local copies: git-ignored, so read only when git tracks a file there


def skipped(rel: str) -> bool:
    """Whether a file is one no net reads: under state/, project/behaviors.json, or in a __pycache__ or
    .harness-export folder (the harness's own git-ignored local copies; files() still reads one git tracks there).

    Args:
        rel: the file's posix path from the .claude folder.

    Returns:
        True when it is left out.
    """
    parts = rel.split("/")
    return parts[0] == "state" or rel == "project/behaviors.json" or "__pycache__" in parts \
        or EXPORT in parts


def tracked_exports(root: Path) -> set[str]:
    """The files git tracks inside a .harness-export folder under root: a file force-added there is read by the nets.

    Args:
        root: the folder read.

    Returns:
        Their posix paths from root; empty with no git or no repository (a release).
    """
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", f":(glob)**/{EXPORT}/**"],
                             capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {p for p in out.stdout.decode("utf-8", "replace").split("\0") if p} if out.returncode == 0 else set()


INSIDE = ("harness/nets", "harness/tests")  # folders inside harness that a net reads only when it names them


def under(rel: str, top: str) -> bool:
    """Whether a path is top or inside it.

    Args:
        rel: a posix path from the .claude folder.
        top: a folder, the same way.

    Returns:
        True when rel is top or under it.
    """
    return rel == top or rel.startswith(top + "/")


def wanted(rel: str, tops: tuple[str, ...]) -> bool:
    """Whether a file is under one of the tops; harness alone leaves out its nets and tests.

    Args:
        rel: the file's posix path from the .claude folder.
        tops: the folders read; harness/nets and harness/tests count only when named.

    Returns:
        True when the file is read.
    """
    return any(under(rel, t) for t in tops) and not any(under(rel, i) and i not in tops for i in INSIDE)


def rooted(code_dir: str | Path) -> bool:
    """Whether a code folder is a repository root with harness/ at the top and the .claude home beside it (the layout
    after the move), rather than a .claude folder or a release.

    Args:
        code_dir: the code folder read.

    Returns:
        True when a .claude folder sits in it.
    """
    return (Path(code_dir) / ".claude").is_dir()


def anchor_of(code_dir: str | Path) -> Optional[Path]:
    """The anchor that starts this tree: anchor.py beside harness/ in a repository root, or beside a .claude folder.

    Args:
        code_dir: the code folder read.

    Returns:
        The anchor's path (it may not exist); None for a release, which has none.
    """
    here = Path(code_dir).resolve()
    if rooted(here):
        return here / "anchor.py"
    return here.parent / "anchor.py" if here.name == ".claude" else None


def files(claude_dir: str | Path, suffixes: tuple[str, ...] = (),
          tops: tuple[str, ...] = ()) -> Iterator[tuple[str, Path]]:
    """(relative posix path, path) of each file of the tree that is read (every file, or those under tops).

    Args:
        claude_dir: the .claude folder read.
        suffixes: the suffixes read (".py"...); () for every file.
        tops: the folders read (wanted); () for the whole tree.

    Returns:
        (posix path from claude_dir, path) of each file, sorted.
    """
    root = Path(claude_dir)
    walked = root / "harness" if rooted(root) else root  # a repository root: its harness/ only, as in a release
    tracked = tracked_exports(root) if any(walked.rglob(EXPORT)) else set()  # git is asked only when there is one
    for path in sorted(walked.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if not path.is_file() or (skipped(rel) and rel not in tracked):
            continue
        if (tops and not wanted(rel, tops)) or (suffixes and path.suffix not in suffixes):
            continue
        yield rel, path


def read(path: str | Path) -> str:
    """The text of a file, as UTF-8 (a BOM is dropped).

    Args:
        path: the file.

    Returns:
        Its text.

    Raises:
        UnicodeDecodeError: the file is not UTF-8.
    """
    return Path(path).read_text(encoding="utf-8-sig")


def python(claude_dir: str | Path, tops: tuple[str, ...]) -> Iterator[tuple[str, ast.Module]]:
    """(relative path, syntax tree) of each Python file under tops. A file that does not decode or parse is left out
    here; size_net reports the first, imports_net the second, so each is reported once.

    Args:
        claude_dir: the .claude folder read.
        tops: the folders read (wanted).

    Returns:
        (posix path from claude_dir, its module's syntax tree) of each file that parses.
    """
    for rel, path in files(claude_dir, (".py",), tops):
        try:
            yield rel, parse(read(path))
        except (SyntaxError, UnicodeDecodeError, ValueError):
            continue


@functools.lru_cache(maxsize=1024)
def parse(text: str) -> ast.Module:
    """The syntax tree of a source text, parsed once for as long as the text is the same: the key is the text itself, so
    a file that changed is never read from a stale entry. A tree is read, never changed.

    Args:
        text: the module's source.

    Returns:
        Its syntax tree.

    Raises:
        SyntaxError: the text does not parse (a failure is not kept, so it is reported each time it is read).
    """
    return ast.parse(text)


def nodes(tree: ast.AST) -> list[ast.AST]:
    """Every node of a tree, in the order of ast.walk, listed once and kept on the tree for the nets that follow.

    Args:
        tree: a syntax tree (a module from parse, or any node).

    Returns:
        The list of its nodes; the same list each time it is asked for.
    """
    found = getattr(tree, "_all_nodes", None)
    if found is None:
        found = list(ast.walk(tree))
        tree._all_nodes = found
    return found


def module_level(tree: ast.Module) -> Iterator[ast.AST]:
    """The nodes that run when the module is imported: everything outside the bodies of functions and lambdas.

    Args:
        tree: the module's syntax tree.

    Returns:
        Each such node (a function's own node, with its decorators and defaults, is one).
    """
    todo = list(tree.body)
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(node))
