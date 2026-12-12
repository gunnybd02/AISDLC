"""size: a .py file has at most 400 lines of code, its docstrings not counted, and 700 lines in all; a .md file at most
300. Docstrings were 39% of the source, and counting them split files that held little code. A file that does not
decode as UTF-8 is reported here, the one net that reads every .py and .md."""
from __future__ import annotations

import ast
from pathlib import Path

from harness.nets import files, nodes, parse, read

LIMITS = {".py": 400, ".md": 300}  # lines of code of a .py file, lines of a .md file
TOTAL = 700  # all the lines of a .py file, docstrings and blank lines too


def docstring_lines(tree: ast.AST) -> set[int]:
    """The line numbers the docstrings of a module, its classes and its functions take.

    Args:
        tree: the parsed module.

    Returns:
        The numbers, from 1.
    """
    out: set[int] = set()
    for node in nodes(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                out.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return out


def code_lines(text: str) -> int:
    """The lines of a Python text that are not docstrings; every line when it does not parse."""
    lines = text.splitlines()
    try:
        docs = docstring_lines(parse(text))
    except SyntaxError:
        return len(lines)
    return sum(1 for n in range(1, len(lines) + 1) if n not in docs)


def check(claude_dir: Path) -> list[str]:
    """Every .py file with more than 400 lines of code or 700 in all, every .md file longer than 300, and every file
    that is not UTF-8.

    Args:
        claude_dir: the .claude folder read.

    Returns:
        "size: <file> has <n> lines ..." and "size: <file> does not decode as UTF-8 ..." lines.
    """
    out = []
    for rel, path in files(claude_dir, tuple(LIMITS)):
        try:
            text = read(path)
        except UnicodeDecodeError as e:
            out.append(f"size: {rel} does not decode as UTF-8 ({e.reason} at byte {e.start})")
            continue
        lines = len(text.splitlines())
        if path.suffix == ".md":
            if lines > LIMITS[".md"]:
                out.append(f"size: {rel} has {lines} lines, at most {LIMITS['.md']}")
            continue
        code = code_lines(text)
        if code > LIMITS[".py"]:
            out.append(f"size: {rel} has {code} lines of code (docstrings not counted), at most {LIMITS['.py']}")
        if lines > TOTAL:
            out.append(f"size: {rel} has {lines} lines in all, at most {TOTAL}")
    return out
