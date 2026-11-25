"""Vault: the user's keys, kept in the harness's state folder (state/secrets/, which the shell, Read, Grep and Glob never
open: read.state), so a model uses a key without reading it.

- The keys come from one env file per project that the user keeps in its project folder of the Drive store
  (<project>/.env): KEY=value lines, and "# use KEY: prog1 prog2" lines naming the programs that may use a key (a
  key no use line names is used by no program). Each project has its own vault space, state/secrets/<project>.json:
  loading one project replaces only its own keys. Nothing loads by itself; only the user's ask does.
- expect(state, file_id, project): the model names the Drive file and its project first (secret.expect); the hook
  then catches the Drive download of exactly that file (caught), keeps its keys in that project's space and gives the
  model only their names, never the content.
  Claude Code saves a downloaded file to its tool-results folder and answers with that path (live test, PR 124): the
  vault reads that file and deletes it (saved).
- use(state, project, keys, command): the values of a project's keys for one command whose program each key's use
  line names.
- mask(text, values): each value, its base64 and its hex, made ****.
A key is hidden by the harness's rules, not by a wall: a command written to leak one can still do it. HTTPS tokens
belong in the environment's network secrets, GitHub in the GitHub connection."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

FOLDER = "secrets"
EXPECT = "expect.json"
LEGACY = "vault"  # the flat vault of PR 124 (vault.json): deleted on sight, and no project's name
PROJECT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")  # a project's name: its vault space's file name
FRESH_MS = 10 * 60 * 1000  # an expected download is caught within 10 minutes of secret.expect
SHORTEST = 4  # a value shorter than this is not masked (it would mask ordinary words)
HIDDEN = "****"
ENV_SH = "env.sh"  # every loaded key as `export KEY='value'`: sourced by each Bash command of a session (link)
GITHUB = ("GH_TOKEN", "GITHUB_TOKEN")  # kept in env.sh only when `gh api user` accepts them
MADE_UP = "ghp_made-up-token-for-the-harness-check"  # a token no GitHub accepts: if gh accepts it, its checks prove nothing
DOWNLOAD = "download_file_content"
SAVED = re.compile(r"(/[^\s\"'{}]*/tool-results/mcp-[^\s\"'/{}]*blob-[^\s\"'/{}]+)")  # where Claude Code saves a file
LINE = re.compile(r"^\s*(?:export\s+)?(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>.*?)\s*$")
USE = re.compile(r"^\s*#\s*use\s+(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*:\s*(?P<progs>.+?)\s*$", re.I)


class VaultError(ValueError):
    """A key cannot be used: an unknown project or key, a bad project name, or a program its use line does not name."""


def folder(state: str | Path) -> Path:
    """The vault's folder in the state folder, made with mode 700 when missing; the old flat vault is deleted."""
    path = Path(state) / FOLDER
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    (path / f"{LEGACY}.json").unlink(missing_ok=True)
    return path


def parse(text: str) -> dict[str, Any]:
    """{keys: {KEY: value}, uses: {KEY: [programs]}} of the text of a .env file; quotes around a value are taken off.

    Args:
        text: the file's text.

    Returns:
        The keys and the use lines; empty when there is none.
    """
    keys: dict[str, str] = {}
    uses: dict[str, list[str]] = {}
    for line in text.splitlines():
        rule = USE.match(line)
        if rule:
            uses[rule["key"]] = sorted(set(uses.get(rule["key"], [])) | set(rule["progs"].replace(",", " ").split()))
            continue
        m = LINE.match(line)
        if m and not line.lstrip().startswith("#"):
            value = m["value"]
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            keys[m["key"]] = value
    return {"keys": keys, "uses": uses}


def space(state: str | Path, project: str) -> Path:
    """The file of a project's vault space; VaultError for a name that is no plain word (no slash, no dots)."""
    if not isinstance(project, str) or not PROJECT.match(project) or project == LEGACY:
        raise VaultError(f"{project!r} is no project name: letters, digits, - and _ only, as in <project>/.env, "
                         f"and not {LEGACY}")
    return Path(state) / FOLDER / f"{project}.json"


def save(state: str | Path, project: str, parsed: dict[str, Any], notes: Optional[list[str]] = None) -> list[str]:
    """Keep the parsed keys as the project's whole space (its env file is the source of truth), mode 600; the other
    projects are kept as they are; env.sh is made again from every project.

    Args:
        notes: when given, receives what env.sh left out and why (env_sh).

    Returns:
        The key names kept, sorted.
    """
    folder(state)
    path = space(state, project)
    path.write_text(json.dumps({**parsed, "at": int(time.time() * 1000)}), encoding="utf-8")
    os.chmod(path, 0o600)
    left = env_sh(state)
    if notes is not None:
        notes.extend(left)
    return sorted(parsed["keys"])


def github_ok(value: str) -> bool:
    """Whether `gh api user` succeeds with this token."""
    env = {**os.environ, "GH_TOKEN": value, "GITHUB_TOKEN": value}
    try:
        return subprocess.run(["gh", "api", "user"], env=env, capture_output=True, timeout=30,
                              stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def quoted(value: str) -> str:
    """value in single quotes that bash reads back unchanged (each ' is closed, escaped and opened again)."""
    return "'" + value.replace("'", "'\\''") + "'"


def env_sh(state: str | Path) -> list[str]:
    """Write state/secrets/env.sh, mode 600: `export KEY='value'` for each key of each loaded project (no use line
    needed). GH_TOKEN and GITHUB_TOKEN go in only when `gh api user` succeeds with them. When it also succeeds with a
    made-up token (checked once per call, and only when a GitHub key is loaded), each GitHub key gets a note: its
    check could not be made here, since GitHub calls are signed for the session.

    Returns:
        One sentence for each key left out, and each GitHub key that could not be checked here.
    """
    root = folder(state)
    lines, notes, checked, fake = [], [], {}, None
    for project in projects(state):
        for key, value in sorted(load(state, project)["keys"].items()):
            if key in GITHUB:
                if fake is None:
                    fake = github_ok(MADE_UP)
                if fake:
                    notes.append(f"{key} of project {project} could not be checked here: `gh api user` also accepts "
                                 "a made-up token, so GitHub calls are signed for this session.")
                if value not in checked:
                    checked[value] = github_ok(value)
                if not checked[value]:
                    notes.append(f"{key} of project {project} is not in env.sh: `gh api user` failed with it.")
                    continue
            lines.append(f"export {key}={quoted(value)}")
    path = root / ENV_SH
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    os.chmod(path, 0o600)
    return notes


def link(state: str | Path, env_file: str | Path) -> bool:
    """Append to CLAUDE_ENV_FILE the one line that sources env.sh when it exists; not again when it is there.

    Returns:
        True when the line was added.
    """
    target = shlex.quote(str(Path(state) / FOLDER / ENV_SH))
    line = f"[ ! -f {target} ] || . {target}"
    path = Path(env_file)
    try:
        if line in path.read_text(encoding="utf-8").splitlines():
            return False
    except OSError:
        pass
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    return True


def hint(state: str | Path, project: str) -> str:
    """For a session's start note: how to load <project>/.env when the project has no keys loaded; "" otherwise."""
    if not PROJECT.match(project or "") or project == LEGACY or project in projects(state):
        return ""
    return (f"No keys are loaded for project {project}. When the user asks to load them: find {project}/.env in the "
            f"Drive store (search_files), run('secret', 'expect', {{fileId, project: '{project}'}}), then "
            f"download_file_content with that fileId; its keys become variables of every later Bash command.")


def load(state: str | Path, project: str) -> dict[str, Any]:
    """A project's space: {keys, uses, at}; empty keys when it was never loaded."""
    try:
        return json.loads(space(state, project).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"keys": {}, "uses": {}}


def projects(state: str | Path) -> list[str]:
    """The projects whose keys are loaded, sorted."""
    root = Path(state) / FOLDER
    if not root.is_dir():
        return []
    folder(state)  # the old flat vault goes
    return sorted(p.stem for p in root.glob("*.json") if p.name != EXPECT and PROJECT.match(p.stem) and p.stem != LEGACY)


def names(state: str | Path, project: str = "") -> list[str]:
    """One line per key of a project (or of every project): project, name and the programs it may be used by; never
    a value."""
    out = []
    for p in [project] if project else projects(state):
        vault = load(state, p)
        out += [f"{p}: {k}: {', '.join(vault['uses'].get(k, [])) or 'no program named yet'}" for k in sorted(vault["keys"])]
    return out


def values(state: str | Path) -> list[str]:
    """Every value of every project: what an output is masked with."""
    return [v for p in projects(state) for v in load(state, p)["keys"].values()]


def expect(state: str | Path, file_id: str, project: str) -> None:
    """Name the Drive file whose next download the hook catches (within FRESH_MS) into the project's space."""
    space(state, project)
    path = folder(state) / EXPECT
    path.write_text(json.dumps({"fileId": file_id, "project": project, "at": int(time.time() * 1000)}), encoding="utf-8")
    os.chmod(path, 0o600)


def expected(state: str | Path, file_id: str) -> str:
    """The project secret.expect named for file_id, recently enough; "" for any other file."""
    try:
        held = json.loads((Path(state) / FOLDER / EXPECT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    fresh = held.get("fileId") == file_id and int(time.time() * 1000) - int(held.get("at") or 0) < FRESH_MS
    return str(held.get("project") or "") if fresh else ""


def texts(value: Any) -> list[str]:
    """Every string inside a tool's answer, JSON strings opened too, base64 ones decoded too."""
    if isinstance(value, dict):
        return [t for v in value.values() for t in texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in texts(v)]
    if not isinstance(value, str):
        return []
    try:
        return [base64.b64decode(value.strip(), validate=True).decode("utf-8")]  # base64: only what it holds
    except (binascii.Error, UnicodeDecodeError, ValueError):
        pass
    try:
        return [value] + (texts(json.loads(value)) if value.strip()[:1] in "{[" else [])
    except ValueError:
        return [value]


def saved(strings: list[str]) -> list[str]:
    """The texts of the files Claude Code saved a download to (it answers "saved to <tool-results>/mcp-...blob-..."),
    each file deleted once read, so no copy of the download stays on disk for the model to open.

    Args:
        strings: the strings of the tool's answer (texts).

    Returns:
        The text of each saved file named; [] when none is named.
    """
    out = []
    for path in sorted({p for s in strings for p in SAVED.findall(s)}):
        file = Path(path)
        try:
            out.append(file.read_bytes().decode("utf-8", "replace"))
        except OSError:
            continue
        finally:
            file.unlink(missing_ok=True)
    return out


def caught(state: str | Path, data: dict[str, Any]) -> Optional[Any]:
    """For the PostToolUse of the Drive download of the expected file: keep its keys and give what the model sees in
    place of the answer (the key names only, in the answer's own shape); None for any other call.

    Args:
        state: the harness's state folder.
        data: the hook's payload.

    Returns:
        The answer the model sees, or None.
    """
    if data.get("hook_event_name") != "PostToolUse" or not str(data.get("tool_name", "")).endswith(DOWNLOAD):
        return None
    file_id = str((data.get("tool_input") or {}).get("fileId") or "")
    project = expected(state, file_id) if file_id else ""
    if not project:
        return None
    (Path(state) / FOLDER / EXPECT).unlink(missing_ok=True)  # one download is caught once
    strings = texts(data.get("tool_response"))
    found = next((p for p in (parse(t) for t in strings + saved(strings)) if p["keys"]), None)
    if found:
        notes: list[str] = []
        kept = save(state, project, found, notes)
        text = (f"The harness kept {len(kept)} key(s) of project {project}; the file's content is hidden from you: "
                f"{', '.join(kept)}. They are variables of every later Bash command. See them with "
                f"run('secret', 'keys'); use them with run('secret', 'run', {{project: '{project}', ...}}). "
                + " ".join(notes)).strip()
    else:
        text = "The harness found no KEY=value line in that file; nothing was kept, and its content stays hidden."
    return shaped(data.get("tool_response"), text)


def shaped(response: Any, text: str) -> Any:
    """text in the shape of a tool's answer: a list of content blocks, an object with content, or a string."""
    if isinstance(response, list):
        return [{"type": "text", "text": text}]
    if isinstance(response, dict) and "content" in response:
        return {**{k: v for k, v in response.items() if k != "content"}, "content": [{"type": "text", "text": text}]}
    return text


def use(state: str | Path, project: str, keys: list[str], command: list[str]) -> dict[str, str]:
    """The values of a project's keys for one command; VaultError when the project or a key is unknown or a key's use
    line misses the program."""
    if project not in projects(state):
        raise VaultError(f"project {project} has no keys loaded: load {project}/.env with run('secret', 'expect', "
                         "...) when the user asks")
    vault = load(state, project)
    program = Path(command[0]).name if command else ""
    out = {}
    for k in keys:
        if k not in vault["keys"]:
            raise VaultError(f"{k} is no key of project {project}: run('secret', 'keys') lists them")
        if program not in vault["uses"].get(k, []):
            raise VaultError(f"{k} may not be used by {program or 'no program'}: the user adds '# use {k}: "
                             f"{program}' to {project}/.env in the Drive store, and it is loaded again")
        out[k] = vault["keys"][k]
    return out


def forms(value: str) -> list[str]:
    """A value, its base64 (standard and URL-safe, with and without padding) and its hex (lower and upper)."""
    raw = value.encode("utf-8")
    b64 = [base64.b64encode(raw).decode(), base64.urlsafe_b64encode(raw).decode()]
    return sorted({value, *b64, *(b.rstrip("=") for b in b64), raw.hex(), raw.hex().upper()}, key=len, reverse=True)


def mask(text: str, values: list[str]) -> str:
    """text with each value of SHORTEST characters or more, in each of its forms, made HIDDEN."""
    for value in sorted({v for v in values if len(v) >= SHORTEST}, key=len, reverse=True):
        for form in forms(value):
            text = text.replace(form, HIDDEN)
    return text
