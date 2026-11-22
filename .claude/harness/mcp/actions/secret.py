"""secret: the user's keys, used without being read (utils/secret/vault.py). expect names the .env file of the Drive
store whose next download the hook keeps in the vault (the model sees only the key names); keys lists the names and the
programs each allows; run gives chosen keys to one command, as environment variables, and masks them in its output."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from harness.utils.contracts import READ, WRITE, ActionContext, ActionError, McpAction
from harness.utils.secret import vault

ACTIONS = [("secret.expect", "Expect"), ("secret.keys", "Keys"), ("secret.run", "Run")]
TIMEOUT = 300
TAIL = 4000


def state_of(ctx: ActionContext) -> Path:
    """The harness's state folder: the ledger's folder."""
    return Path(ctx.ports["ledger"].path).parent


class Expect(McpAction):
    """secret.expect: the Drive file whose next download the hook keeps in the vault."""
    block, name, effect = "secret", "expect", WRITE
    summary = ("Name the .env file of the Drive store (its fileId) before downloading it: the hook keeps its keys in the "
               "vault and you see only their names, never the content")
    args_schema = {"type": "object", "properties": {"fileId": {"type": "string"}}, "required": ["fileId"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Keep the expected file id; answer the one Drive call to make next."""
        file_id = str(args["fileId"]).strip()
        if not file_id or "/" in file_id:
            raise ActionError("fileId is the Drive id of the .env file (search_files finds it)")
        vault.expect(state_of(ctx), file_id)
        return (f"Now download it, once, within 10 minutes: the Google Drive tool download_file_content with fileId "
                f"{file_id}. The harness keeps its keys and answers with their names only.")


class Keys(McpAction):
    """secret.keys: the names of the vault's keys and the programs each allows."""
    block, name, effect = "secret", "keys", READ
    summary = "List the vault's keys by name, with the programs each may be used by; never a value"
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """One line per key; or how to load the vault when it is empty."""
        lines = vault.names(state_of(ctx))
        return "\n".join(lines) if lines else ("The vault is empty: find the .env file in the Drive store, then "
                                               "run('secret', 'expect', {fileId}) and download it.")


class Run(McpAction):
    """secret.run: one command with chosen keys as environment variables, its output masked."""
    block, name, effect = "secret", "run", WRITE
    summary = ("Run one command (a list of words, no shell unless the program is one) with keys of the vault as "
               "environment variables, when the .env allows each key for that program; values are masked in the output")
    args_schema = {"type": "object", "properties": {"keys": {"type": "array"}, "command": {"type": "array"},
                                                    "cwd": {"type": "string"}}, "required": ["keys", "command"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Run the command with the keys; answer its exit code and its masked output. ActionError for a bad call, a
        key unknown or not allowed for the program."""
        keys, command = args["keys"], args["command"]
        if not keys or not all(isinstance(k, str) and k for k in keys):
            raise ActionError("keys are the names of vault keys: run('secret', 'keys') lists them")
        if not command or not all(isinstance(w, str) and w for w in command):
            raise ActionError("command is a list of words, e.g. ['psql', '-c', 'select 1']")
        cwd = str(args.get("cwd") or os.getcwd())
        if not Path(cwd).is_dir():
            raise ActionError(f"{cwd} is not a folder")
        state = state_of(ctx)
        try:
            values = vault.use(state, keys, command)
        except vault.VaultError as e:
            raise ActionError(str(e)) from e
        try:
            p = subprocess.run(command, cwd=cwd, env={**os.environ, **values}, capture_output=True, text=True,
                               timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            code, output = p.returncode, (p.stdout or "") + (p.stderr or "")
        except (OSError, subprocess.TimeoutExpired) as e:
            code, output = -1, f"{type(e).__name__}: {e}"
        shown = vault.mask(output, list(vault.load(state)["keys"].values()))
        return f"{command[0]} with {', '.join(keys)}: exit {code}" + ("\n" + shown[-TAIL:] if shown.strip() else "")
