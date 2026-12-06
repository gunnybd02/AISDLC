"""The context folder, with one owner of its shape. A folder on the agent's machine (given by path, else the
HARNESS_CONTEXT setting; how it got there is the situation's own: a clone, a Drive download, a copy) holds:

    repos.yaml            name: {url, base?, verify?} per repository
    <name>/semantic.yaml  repo, modules: {module: {path?, does?, features?: {feature: {does?, why?, ac?, code?,
                          tests?, call?}}}}

This is the semantic layer, written by people: what a feature does, why it exists, the rules it keeps (ac). The code
layer (importers, the tests a change reaches) is computed from the clone (utils/context/codemap.py), never written.

A repository is found by its URL in any form (utils/git/github.repo_key). Only these two files are read."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from harness.utils.context import yamlite
from harness.utils.git.github import repo_key

SETTING = "HARNESS_CONTEXT"
REPOS = "repos.yaml"
MAP = "semantic.yaml"
MOST = 10  # the most hits where answers


class ContextError(ValueError):
    """A context folder, file or row is missing or broken: the message says what to make."""


def folder_of(path: str = "", make: bool = False) -> Path:
    """The context folder: the path given, else the HARNESS_CONTEXT setting; it must be a folder on this machine, or,
    with make (map's own call), a missing one is made with its parents (never over a file)."""
    raw = str(path or os.environ.get(SETTING, "")).strip()
    if not raw:
        raise ContextError(f"no context folder: give path, or set {SETTING} to a folder on this machine")
    folder = Path(raw).expanduser()
    if make and not folder.exists():
        folder.mkdir(parents=True)
    if not folder.is_dir():
        raise ContextError(f"{folder} is no folder on this machine: bring the context folder here (a clone, a Drive "
                           "download or a copy), then give its path")
    return folder


def read(file: Path) -> Any:
    """A context file's value; its YAML problem is named with the file."""
    try:
        return yamlite.load(file.read_text(encoding="utf-8"))
    except yamlite.YamlError as e:
        raise ContextError(f"{file}: {e}") from None


def repos(folder: Path) -> dict[str, dict[str, Any]]:
    """The rows of repos.yaml ({} with no file); each row needs a url."""
    file = folder / REPOS
    data = read(file) if file.is_file() else {}
    if not isinstance(data, dict):
        raise ContextError(f"{file}: expected one row per repository (name: {{url: ...}})")
    for name, row in data.items():
        if not isinstance(row, dict) or not str(row.get("url") or "").strip():
            raise ContextError(f"{file}: the row {name} needs a url")
    return data


def find(folder: Path, url: str) -> tuple[str, dict[str, Any]] | None:
    """(name, row) of the repository whose url names the same owner and name as url; None for none."""
    key = repo_key(url)
    return next(((n, r) for n, r in repos(folder).items() if key and repo_key(r["url"]) == key), None)


def repo_map(path: str, url: str) -> dict[str, Any]:
    """A repository's map from the context folder.

    Args:
        path: the context folder ("" for the HARNESS_CONTEXT setting).
        url: the repository's URL or remote, in any form.

    Returns:
        {name, row, map, file, folder}: its repos.yaml row and its semantic.yaml.

    Raises:
        ContextError: no folder, no row for the repository, no map, or a broken file; the message says what to make.
    """
    folder = folder_of(path)
    found = find(folder, url)
    if found is None:
        raise ContextError(f"{folder / REPOS} has no row for {repo_key(url) or url or 'this folder'}: run "
                           "context map from its clone, or add the row (name: {url: ...})")
    name, row = found
    file = folder / name / MAP
    if not file.is_file():
        raise ContextError(f"{file} is missing: run context map from the repository's clone to draft it")
    data = read(file)
    if not isinstance(data, dict) or not isinstance(data.get("modules") or {}, dict):
        raise ContextError(f"{file}: expected modules: {{module: {{does, features}}}}")
    return {"name": name, "row": row, "map": data, "file": str(file), "folder": str(folder)}


def digest(rmap: dict[str, Any]) -> str:
    """The sha256 of a repository's map file as it is."""
    return hashlib.sha256(Path(rmap["file"]).read_bytes()).hexdigest()


def save(rmap: dict[str, Any]) -> str:
    """Write a repository's map back to its file (the comment lines at its head are kept); returns the file's sha256."""
    file = Path(rmap["file"])
    old = file.read_text(encoding="utf-8").splitlines()
    head = [line for line in old[:next((i for i, x in enumerate(old) if not x.startswith("#")), len(old))]]
    text = "".join(f"{line}\n" for line in head) + yamlite.dump(rmap["map"])
    file.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def note(rmap: dict[str, Any], name: str, why: str, ac: list[str],
         clear: list[str] | None = None) -> tuple[str, list[str]]:
    """Set a feature's why and ac in the map and save it.

    Args:
        rmap: a repository's map (repo_map).
        name: the feature (module.feature, or a short name only one module holds).
        why: what the feature is for ("" keeps the old one).
        ac: the rules it keeps (an empty list keeps the old ones).

    Returns:
        The old (why, ac).

    Raises:
        ContextError: the name is no one feature of the map, or clear names more than why and ac.
    """
    clear = [str(c) for c in clear or []]
    if any(c not in ("why", "ac") for c in clear):
        raise ContextError(f"clear names only why or ac, not {', '.join(c for c in clear if c not in ('why', 'ac'))}")
    entry = feature(rmap, name)
    if entry is None or name in (rmap["map"].get("modules") or {}):
        raise ContextError(f"the map of {rmap['name']} has no one feature {name} (module.feature, or a short name "
                           "only one module holds): run context where first")
    old = (str(entry.get("why") or ""), listed(entry.get("ac")))
    if "why" in clear:
        entry["why"] = ""
    if "ac" in clear:
        entry["ac"] = []
    if why:
        entry["why"] = why
    if ac:
        entry["ac"] = ac
    save(rmap)
    return old


def listed(value: Any) -> list[str]:
    """A file entry as a list of paths (one text or a list)."""
    return [str(v) for v in value] if isinstance(value, list) else ([str(value)] if value else [])


def paths(items: list[str], clone: str) -> str:
    """The paths joined, each one the clone no longer holds marked gone (none marked with no clone)."""
    return ", ".join(p + (" (gone)" if clone and not (Path(clone) / p).exists() else "") for p in items)


def entries(rmap: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """(name, entry) of each module and each feature (module.feature), in the map's order."""
    out = []
    for module, m in (rmap["map"].get("modules") or {}).items():
        m = m if isinstance(m, dict) else {}
        out.append((str(module), m))
        out += [(f"{module}.{f}", e if isinstance(e, dict) else {}) for f, e in (m.get("features") or {}).items()]
    return out


def feature(rmap: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The module or feature named exactly (module.feature, or a module), else the one feature whose short name it is;
    None for none or more than one."""
    found = dict(entries(rmap))
    if name in found:
        return found[name]
    short = [e for n, e in found.items() if "." in n and n.rsplit(".", 1)[1] == name]
    return short[0] if len(short) == 1 else None


def features_of(rmap: dict[str, Any], files: list[str]) -> list[tuple[str, dict[str, Any]]]:
    """(name, entry) of each feature whose code holds one of files, in the map's order."""
    wanted = {str(f) for f in files}
    return [(n, e) for n, e in entries(rmap) if "." in n and wanted & set(listed(e.get("code")))]


def where(rmap: dict[str, Any], words: str, clone: str = "") -> list[str]:
    """The modules and features that match words, best first: a word in an entry's name counts 2 (the name is its
    owner), in its does, why, ac, call, path or code 1; ties keep the map's order.

    Args:
        rmap: a repository's map (repo_map).
        words: what is looked for.
        clone: the repository's clone, to mark files that are gone ("" marks none).

    Returns:
        Per hit, "name: does" and its path, code, tests and call lines; one line when nothing matches.
    """
    terms = [t for t in str(words).lower().split() if t]
    scored = []
    for name, entry in entries(rmap):
        text = " ".join([str(entry.get("does") or ""), str(entry.get("why") or ""), str(entry.get("call") or "")]
                        + listed(entry.get("ac")) + listed(entry.get("path")) + listed(entry.get("code"))).lower()
        score = sum(2 if t in name.lower() else 1 if t in text else 0 for t in terms)  # its name is its owner
        if score:
            scored.append((-score, len(scored), name, entry))
    if not scored:
        return [f"Nothing in the map of {rmap['name']} matches: {words} ({rmap['file']})"]
    out = []
    for _, _, name, entry in sorted(scored)[:MOST]:
        out.append(f"{name}: {entry.get('does') or '(no does line)'}")
        for key in ("path", "code", "tests"):
            if listed(entry.get(key)):
                out.append(f"  {key}: {paths(listed(entry.get(key)), clone)}")
        if entry.get("call"):
            out.append(f"  call: {entry['call']}")
    return out
