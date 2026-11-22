"""secret: the user's keys, used without being read (utils/secret/vault.py), one vault space per project. Nothing loads
by itself: when the user asks, expect names env/<project>.env of the Drive store and its project, and the hook keeps
its next download in that project's space (the model sees only the key names); keys lists projects, names and the
programs each key may be used by; run gives chosen keys of one project to one command, as environment variables, and
masks every loaded value in its output."""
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
    """secret.expect: the Drive file whose next download the hook keeps in a project's space."""
    block, name, effect = "secret", "expect", WRITE
    summary = ("When the user asks to load a project's keys: name env/<project>.env of the Drive store (its fileId) and "
               "the project before downloading it; the hook keeps its keys in that project's space and you see only "
               "their names, never the content")
    args_schema = {"type": "object", "properties": {"fileId": {"type": "string"}, "project": {"type": "string"}},
                   "required": ["fileId", "project"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Keep the expected file id and project; answer the one Drive call to make next."""
        file_id = str(args["fileId"]).strip()
        if not file_id or "/" in file_id:
            raise ActionError("fileId is the Drive id of env/<project>.env (search_files finds it)")
        try:
            vault.expect(state_of(ctx), file_id, args["project"])
        except vault.VaultError as e:
            raise ActionError(str(e)) from e
        return (f"Now download it, once, within 10 minutes: the Google Drive tool download_file_content with fileId "
                f"{file_id}. The harness keeps its keys as project {args['project']} and answers with their names only.")


class Keys(McpAction):
    """secret.keys: the projects, the names of their keys and the programs each may be used by."""
    block, name, effect = "secret", "keys", READ
    summary = "List the loaded projects and their keys by name, with the programs each may be used by; never a value"
    args_schema = {"type": "object", "properties": {"project": {"type": "string"}}, "required": []}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """One line per key ("project: KEY: programs"); or that nothing is loaded."""
        try:
            lines = vault.names(state_of(ctx), str(args.get("project") or ""))
        except vault.VaultError as e:
            raise ActionError(str(e)) from e
        return "\n".join(lines) if lines else ("No keys are loaded. Keys load only when the user asks: find "
                                               "env/<project>.env in the Drive store, run('secret', 'expect', "
                                               "{fileId, project}) and download it.")


class Run(McpAction):
    """secret.run: one command with chosen keys of a project as environment variables, its output masked."""
    block, name, effect = "secret", "run", WRITE
    summary = ("Run one command (a list of words) with keys of one project as environment variables, when its env file "
               "names that program for each key; every loaded value is masked in the output")
    args_schema = {"type": "object", "properties": {"project": {"type": "string"}, "keys": {"type": "array"},
                                                    "command": {"type": "array"}, "cwd": {"type": "string"}},
                   "required": ["project", "keys", "command"]}
    needs = ("ledger",)

    def run(self, ctx: ActionContext, args: dict[str, Any]) -> str:
        """Run the command with the keys; answer its exit code and its masked output. ActionError for a bad call, an
        unknown project or key, or a program a key's use line does not name."""
        project, keys, command = args["project"], args["keys"], args["command"]
        if not keys or not all(isinstance(k, str) and k for k in keys):
            raise ActionError("keys are the names of a project's keys: run('secret', 'keys') lists them")
        if not command or not all(isinstance(w, str) and w for w in command):
            raise ActionError("command is a list of words, e.g. ['psql', '-c', 'select 1']")
        cwd = str(args.get("cwd") or os.getcwd())
        if not Path(cwd).is_dir():
            raise ActionError(f"{cwd} is not a folder")
        state = state_of(ctx)
        try:
            values = vault.use(state, project, keys, command)
        except vault.VaultError as e:
            raise ActionError(str(e)) from e
        try:
            p = subprocess.run(command, cwd=cwd, env={**os.environ, **values}, capture_output=True, text=True,
                               timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            code, output = p.returncode, (p.stdout or "") + (p.stderr or "")
        except (OSError, subprocess.TimeoutExpired) as e:
            code, output = -1, f"{type(e).__name__}: {e}"
        shown = vault.mask(output, vault.values(state))
        return (f"{command[0]} with {project}: {', '.join(keys)}: exit {code}"
                + ("\n" + shown[-TAIL:] if shown.strip() else ""))
