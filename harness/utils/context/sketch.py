"""map: a first draft of a repository's map, from its code alone: each folder that holds code files is a module, each
code file a feature, its does line the first line of its Python docstring (empty for other languages: people and
agents fill it), its why and ac empty (only people know them), its tests the test files named after it. The draft goes to <name>/semantic.yaml of the context folder
only when the repository has no map there, and its repos.yaml row is appended; an existing map is never written
over (utils/context/semantic.py owns the folder's shape)."""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from typing import Any, Optional

from harness.utils.context import semantic, yamlite
from harness.utils.git.github import repo_key
from harness.utils.plan.files import is_test
from harness.utils.plan.stop import is_code

SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".harness-export", ".tox", ".idea"}
MOST = 2000  # the most code files a draft reads
STEM = re.compile(r"^test_|_test$|\.(test|spec)$")


def first_line(path: Path) -> str:
    """The first sentence of a Python file's docstring, wrapped lines joined by a space, cut at 200 with "..."; "" for another language, none, or a file that does not parse."""
    if path.suffix != ".py" or not path.is_file():
        return ""
    try:
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8", errors="replace"))) or ""
    except (SyntaxError, ValueError):
        return ""
    paragraph = re.split(r"\n\s*\n", doc.strip())[0]
    text = " ".join(paragraph.split())
    found = re.search(r"\.(\s|$)", text)
    if found:
        text = text[:found.start() + 1]
    return text[:200] + "..." if len(text) > 200 else text


def files_of(clone: Path) -> tuple[list[str], dict[str, list[str]]]:
    """The code files (not tests) and the tests by the stem they are named after, paths from the clone."""
    code: list[str] = []
    tests: dict[str, list[str]] = {}
    for top, dirs, names in os.walk(clone):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for name in sorted(names):
            rel = (Path(top) / name).relative_to(clone).as_posix()
            if not is_code(rel):
                continue
            if is_test(rel):
                tests.setdefault(STEM.sub("", Path(name).stem), []).append(rel)
            elif len(code) < MOST:
                code.append(rel)
    return code, tests


def draft(clone: str | Path, url: str) -> dict[str, Any]:
    """The draft map of a clone: {repo, modules: {folder: {path, does, features: {stem: {does, code, tests}}}}}."""
    clone = Path(clone)
    code, tests = files_of(clone)
    modules: dict[str, Any] = {}
    for rel in code:
        folder, stem = str(Path(rel).parent.as_posix()), Path(rel).stem
        if stem == "__init__":
            continue
        name = folder if folder != "." else "(root)"
        module = modules.setdefault(name, {"path": f"{folder}/" if folder != "." else "./",
                                           "does": first_line(clone / folder / "__init__.py"), "features": {}})
        feature: dict[str, Any] = {"does": first_line(clone / rel), "why": "", "ac": [], "code": [rel]}
        if tests.get(stem):
            feature["tests"] = tests[stem]
        module["features"][stem if stem not in module["features"] else Path(rel).name] = feature
    return {"repo": url, "modules": modules}


def write(path: str, url: str, clone: str, name: Optional[str] = None) -> dict[str, Any]:
    """Draft a repository's map into the context folder, only when it has none.

    Args:
        path: the context folder ("" for the HARNESS_CONTEXT setting).
        url: the repository's URL.
        clone: its clone on this machine.
        name: its folder name in the context (default: its repos.yaml row's, else the repository's name).

    Returns:
        {file, name, modules, features, row}: the map written and whether a repos.yaml row was added.

    Raises:
        semantic.ContextError: no path, a path that is a file, a map already there, or a name another repository
            holds (a missing folder is made).
    """
    folder = semantic.folder_of(path, make=True)
    found = semantic.find(folder, url)
    name = found[0] if found else (name or repo_key(url).split("/")[-1] or Path(clone).name)
    rows = semantic.repos(folder)
    if not found and name in rows:
        raise semantic.ContextError(f"{folder / semantic.REPOS} already names {name} for {rows[name]['url']}: give "
                                    "another name")
    file = folder / name / semantic.MAP
    if file.exists():
        raise semantic.ContextError(f"{file} exists: map never writes over a map; correct it by hand")
    data = draft(clone, url)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("# A first draft from the code: correct each does line, and write why and ac (its rules).\n"
                    f"{yamlite.dump(data)}", encoding="utf-8")
    if not found:
        repos = folder / semantic.REPOS
        before = repos.read_text(encoding="utf-8") if repos.is_file() else ""
        joint = "" if not before or before.endswith("\n") else "\n"
        repos.write_text(before + joint + yamlite.dump({name: {"url": url}}), encoding="utf-8")
    features = sum(len(m["features"]) for m in data["modules"].values())
    return {"file": str(file), "name": name, "modules": len(data["modules"]), "features": features, "row": not found}
