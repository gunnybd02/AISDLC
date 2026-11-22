"""Vault: the user's keys, kept in the harness's state folder (state/secrets/, which the shell, Read, Grep and Glob never
open: read.state), so a model uses a key without reading it.

- The keys come from a .env file the user keeps in the Drive store: KEY=value lines, and "# use KEY: prog1 prog2"
  lines naming the programs that may use a key (a key no use line names is used by no program).
- expect(state, file_id): the model names the Drive file first (secret.expect); the hook then catches the Drive
  download of exactly that file (caught), keeps its keys and gives the model only their names, never the content.
  Claude Code saves a downloaded file to its tool-results folder and answers with that path (live test, PR 124): the
  vault reads that file and deletes it (saved).
- use(state, keys, command): the values of keys for one command whose program each key's use line names.
- mask(text, values): each value, its base64 and its hex, made ****.
A key is hidden by the harness's rules, not by a wall: a command written to leak one can still do it. HTTPS tokens
belong in the environment's network secrets, GitHub in the GitHub connection."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

FOLDER = "secrets"
VAULT = "vault.json"
EXPECT = "expect.json"
FRESH_MS = 10 * 60 * 1000  # an expected download is caught within 10 minutes of secret.expect
SHORTEST = 4  # a value shorter than this is not masked (it would mask ordinary words)
HIDDEN = "****"
DOWNLOAD = "download_file_content"
SAVED = re.compile(r"(/[^\s\"'{}]*/tool-results/mcp-[^\s\"'/{}]*blob-[^\s\"'/{}]+)")  # where Claude Code saves a file
LINE = re.compile(r"^\s*(?:export\s+)?(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>.*?)\s*$")
USE = re.compile(r"^\s*#\s*use\s+(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*:\s*(?P<progs>.+?)\s*$", re.I)


class VaultError(ValueError):
    """A key cannot be used: unknown, or not allowed for the program."""


def folder(state: str | Path) -> Path:
    """The vault's folder in the state folder, made with mode 700 when missing."""
    path = Path(state) / FOLDER
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)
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


def save(state: str | Path, parsed: dict[str, Any]) -> list[str]:
    """Keep the parsed keys as the whole vault (the .env file is the source of truth), mode 600.

    Returns:
        The key names kept, sorted.
    """
    path = folder(state) / VAULT
    path.write_text(json.dumps({**parsed, "at": int(time.time() * 1000)}), encoding="utf-8")
    os.chmod(path, 0o600)
    return sorted(parsed["keys"])


def load(state: str | Path) -> dict[str, Any]:
    """The vault: {keys, uses, at}; empty keys when nothing was loaded."""
    try:
        return json.loads((Path(state) / FOLDER / VAULT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"keys": {}, "uses": {}}


def names(state: str | Path) -> list[str]:
    """One line per key: its name and the programs it allows; never a value."""
    vault = load(state)
    return [f"{k}: {', '.join(vault['uses'].get(k, [])) or 'no program named yet'}" for k in sorted(vault["keys"])]


def expect(state: str | Path, file_id: str) -> None:
    """Name the Drive file whose next download the hook catches (within FRESH_MS)."""
    path = folder(state) / EXPECT
    path.write_text(json.dumps({"fileId": file_id, "at": int(time.time() * 1000)}), encoding="utf-8")
    os.chmod(path, 0o600)


def expected(state: str | Path, file_id: str) -> bool:
    """Whether file_id is the file secret.expect named, recently enough."""
    try:
        held = json.loads((Path(state) / FOLDER / EXPECT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return held.get("fileId") == file_id and int(time.time() * 1000) - int(held.get("at") or 0) < FRESH_MS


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
    if not file_id or not expected(state, file_id):
        return None
    (Path(state) / FOLDER / EXPECT).unlink(missing_ok=True)  # one download is caught once
    strings = texts(data.get("tool_response"))
    found = next((p for p in (parse(t) for t in strings + saved(strings)) if p["keys"]), None)
    if found:
        kept = save(state, found)
        text = (f"The harness kept {len(kept)} key(s) from the .env file; its content is hidden from you: "
                f"{', '.join(kept)}. See them with run('secret', 'keys'); use them with run('secret', 'run', ...).")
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


def use(state: str | Path, keys: list[str], command: list[str]) -> dict[str, str]:
    """The values of keys for one command; VaultError when a key is unknown or its use line misses the program."""
    vault = load(state)
    program = Path(command[0]).name if command else ""
    out = {}
    for k in keys:
        if k not in vault["keys"]:
            raise VaultError(f"{k} is no key of the vault: load the .env file with run('secret', 'expect', ...) first")
        if program not in vault["uses"].get(k, []):
            raise VaultError(f"{k} may not be used by {program or 'no program'}: the user adds '# use {k}: "
                             f"{program}' to the .env file in the Drive store, and it is loaded again")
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
