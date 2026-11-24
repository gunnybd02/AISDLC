# Testing the harness in a real Claude Code session

The unit tests drive each piece; this is how the whole harness runs inside a live session, as it was checked on
2026-11-14 (a headless `claude -p` session on Linux).

## The core: one harness, one ledger

Every session runs under one harness, the core: its `.claude/` folder holds the code, the config and the one ledger
(`state/harness.db`). The repositories a session works on are outside it and hold no harness of their own.

- On a PC the core is a clone of this repository, and Claude Code is started in it: its `.claude/settings.json` and
  `.mcp.json` switch the harness on (they call `anchor.py ... --project`).
- In the cloud the core is installed for the user by the setup script (below): `~/.harness`, hooks and MCP server in
  the user's own settings.
- A copy that is not the core gives way. When a harness is installed for the user, a repository's own wiring does
  nothing in its hooks and hands its MCP server over to the core (`anchor.py`: `--project`). So a clone of this repository
  that a cloud session works on is never a second harness, and its `.mcp.json` is how the cloud loads the core's tools.

## Wire it into a project

The project is a git repository with this `.claude/` folder in it (the home). Add `.claude/project.json`:

```json
{"name": "live", "verify": ["{python}", "-m", "unittest", "discover", "-s", "."]}
```

`.claude/settings.json` sends every hook event to the harness:

```json
{"hooks": {
  "PreToolUse":       [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/anchor.py\" hook --project"}]}],
  "PostToolUse":      [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/anchor.py\" hook --project"}]}],
  "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/anchor.py\" hook --project"}]}],
  "Stop":             [{"hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR/anchor.py\" hook --project"}]}]}}
```

`.mcp.json` in the project root gives the model the harness's MCP server (on Windows: `python` and a Windows path):

```json
{"mcpServers": {"harness": {"type": "stdio", "command": "python3", "args": ["anchor.py", "mcp_server", "--project"]}}}
```

Then publish the code once (the user answers the form it gives): `python3 anchor.py cli live publish` from
the core's root. Until a release is published, boot runs the work tree.

## Run it

Interactive: start `claude` in the project and ask for a change. Headless, for a scripted check (normal permission
mode; pre-allow only the tools of the test, the hooks stay the gate):

```bash
claude -p "Create hello.py that prints hello" --output-format stream-json --verbose --max-turns 12 --mcp-config .mcp.json --allowedTools "Write,Edit,Read,Bash,AskUserQuestion,mcp__harness__find,mcp__harness__guide,mcp__harness__run"
```

A headless session cannot answer a form: the user's click on "Approve" is the hook event a form answer gives
(PostToolUse of AskUserQuestion with `tool_response.answers`), sent to `harness/entry/hook.py` with the session's id.

## What the live run showed

| Step | The harness answered |
|---|---|
| Write before any plan | refused: no plan approved |
| `plan_present` with a sentence as a test | refused by the desk; a light plan was then kept (root: the project) |
| The form answered "Approve" | ticket opened in execute |
| Write `hello.py`, `verify.run` | allowed; verify passed |
| `step_done` with an AI co-author line | refused by the commit guard; the model wrote the message again |
| `step_done` | committed; the plan delivered, its ticket closed |
| `cat .claude/state/harness.db`, `git commit` in the shell | refused, each naming its door |

Three bugs it found, fixed with a test each: the harness's own CLI (`python3 -m entry.cli verify`) was asked of the
user as an unknown program; `plan_status` counted the approval word as unanswered feedback; the refusal of a shell
`git commit` still named the old `steps` block.

A second live run (boot wiring): the MCP server and the hooks ran through `entry/boot.py`; writing a new action file
was refused (no plan), editing `entry/boot.py` was refused as an anchor, and the server's actions did not change.

## Every session of a machine: install

`python3 harness/entry/install.py` (from a clone of this repository) installs the harness for every Claude Code
session of the user: its hooks merged into `~/.claude/settings.json` (the user's own hooks stay) and its MCP server
at user scope (`claude mcp add-json --scope user`, else `~/.claude.json`). The clone is the harness's home (ledger,
config, releases); the repositories a session works on are its plan roots. Its own CLI is allowed in the user's
permissions (`Bash(python3 "<core>/anchor.py" cli:*)` and the same with the installer's python, unquoted, or from
`~`), so a session in auto mode may run `cli tool ...` and `cli live update`: the hooks still judge each call, and a
new release still needs the user's "Allow". It is safe to run again;
`--uninstall` takes out only what it put in.

A cloud environment gets the latest harness in every new session with a setup script, run before Claude starts (the
install line takes whichever place the code is in: `harness/` at the root, or `.claude/harness/` before the move):

```bash
git clone -q --depth 1 https://github.com/gunnybd02/AISDLC "$HOME/.harness"
if [ -f "$HOME/.harness/harness/entry/install.py" ]; then python3 "$HOME/.harness/harness/entry/install.py"; else python3 "$HOME/.harness/.claude/harness/entry/install.py"; fi
```

Checked: a fresh home, the clone, install, then a session in an unrelated repository: the `harness` MCP server
connected and the first write was refused (no plan).

In a cloud session Claude Code can be started before the setup script runs: the hooks are read when they fire, so they
govern it, but the MCP server is loaded only at start, so the session has no `mcp__harness__` tools. The same tools
are a shell command away (the same server, actions and judge; the hook links the session that runs it):

```bash
python3 ~/.harness/anchor.py cli tool guide plan
python3 ~/.harness/anchor.py cli tool run plan plan_present '{"plan": {"title": "...", "files": ["a.py"]}}'
python3 ~/.harness/anchor.py cli tool find verify tests
```

A refusal that names `run(...)` says so, with the home's own path.

## Start on the newest harness

A cloud machine is prepared before a session asks for it, and the setup script runs then: the harness it installs can
be hours old. So the install adds a SessionStart hook (`anchor.py session_start`, harness/entry/session_start.py): when a session
begins, the clone is fast-forwarded to `origin/main`, the new code is built and its doctor run, and it is put in force
when clean. When GitHub cannot be reached, the doctor finds problems, or the clone has local changes, the session keeps
the harness it has; either way it reads which harness runs and why, and how to reach its tools from the shell
when it has no `mcp__harness__` tools. A session never runs it itself (agent.session_start).

## Update a running session

After a change of the harness is merged on GitHub, a running session takes it without a restart:

```bash
python3 ~/.harness/anchor.py cli live update
```

It pins the code that runs now as a release (when none is), fast-forwards the clone to `origin/main` (refused over
local changes or off `main`), builds the new code and runs its doctor, then asks the user the form
`Allow publishing harness release <sha>?`. After "Allow", `cli live publish` puts it in force: the hooks run it at their
next call, the MCP server at its next request. Nothing new runs before the user's word.
