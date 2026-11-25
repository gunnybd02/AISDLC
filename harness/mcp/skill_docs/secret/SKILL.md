---
name: secret
description: Use the user's own keys (database passwords, SSH keys, Docker logins, GH_TOKEN, any secret a command needs inside the container) without reading them - when the user asks, load <project>/.env of the Drive store with secret.expect and one Drive download; its keys are then variables of every later Bash command, as on the user's own computer; list keys with secret.keys; secret.run runs a command with only named keys, its output masked.
---
# Secret
The user keeps one env file per project in its project folder of the Drive store (the folder `HARNESS_DRIVE_FOLDER`
names): `AISDLC/.env`, `Aegis/.env`... The harness keeps each project's keys in its own space in its state
folder, which the shell, Read, Grep and Glob never open. You use a key by project and name; you never see its value.

**Nothing loads by itself.** A session starts with no key loaded; when its project has none, the session's start note
gives the calls that load `<project>/.env`. Load a project's keys only when the user asks for them.

**Keys in every command (the user's choice, 2026-11-24, plan 105).** Each load rewrites `state/secrets/env.sh` (mode
600): `export KEY='value'` for every key of every loaded project, no `# use` line needed. Each session's start adds one
line to Claude Code's `CLAUDE_ENV_FILE` that sources it, so every later Bash command has the keys, as on the user's own
computer (from the next session start after the harness got it). `GH_TOKEN` and `GITHUB_TOKEN` go in only when
`gh api user` works with them (a bad token never breaks the shell's GitHub calls; the load's answer says when one was
left out). Reading `env.sh` or the vault stays refused. Use a key by its name in a command (`$KEY`); never print it:
a Bash command's output is not masked.

**GitHub in a cloud session (proven live, 2026-11-24).** The proxy signs every call to GitHub with the session's own
GitHub connection: `gh api user` answers the same with the loaded `GH_TOKEN`, a fake token or none, and
`gh auth status` says "invalid" for any of them. So in the cloud the loaded `GH_TOKEN` is in every Bash command but
GitHub never sees it; `gh` works through the connection. The gh check above cannot tell a bad token there; a token's
own validity shows only on the user's computer. The load says so (plan 107): when `gh api user` also accepts a made-up
token (one call per load, only when a GitHub key is loaded), each GitHub key still goes into env.sh, and the answer
says "`<KEY>` of project `<project>` could not be checked here".

## Which key goes where
| Key | Where | Why |
|---|---|---|
| HTTPS API token (OpenAI, Jira, Slack...) | the environment's network secrets (a secure card) | the proxy adds it outside the container: a real wall |
| GitHub | the GitHub connection | the proxy adds it already |
| a secret used inside the container (database, SSH, Docker, a CLI's password) | `<project>/.env` in the Drive store, used by `secret.run` | hidden by the harness's rules |

## The env file of a project
One `KEY=value` per line. Every key is in every Bash command (above); `secret.run`, the stricter way, gives a key
only to the programs a `# use KEY: <programs>` line names. A project's name is
letters, digits, `-` and `_`. The template is `env.example` in the root of the Drive store:
```
# Copy this file to <project>/.env in the Drive store, then fill in the values.
# One KEY=value per line. A key is used only by the programs its "# use" line names.
# HTTPS API tokens go in the environment's network secrets; GitHub uses the GitHub connection.

# use DATABASE_URL: psql pg_dump
DATABASE_URL=<the postgres URL, with its user and password>

# use DOCKER_PASSWORD: sh
DOCKER_PASSWORD=

# use DEMO_SECRET: sh
DEMO_SECRET=change-me
```

## Steps (when the user asks to load a project's keys)
1. Find the file: the Drive tool `search_files` with `title = '<project>' and parentId = '<store folder id>'` gives
   the project folder; then `title = '.env' and parentId = '<project folder id>'`.
2. `run("secret", "expect", {"fileId": "<its id>", "project": "<project>"})`.
3. Download it once with the Drive tool `download_file_content` and that fileId, within 10 minutes. The hook keeps
   the keys in that project's space (the other projects stay as they are); you see only their names. Claude Code
   saves a downloaded file to its tool-results folder: the hook reads that copy and deletes it. Never download an env
   file any other way.
4. `run("secret", "keys")` lists every loaded project, its keys and the programs each may be used by
   (`{"project": "<project>"}` for one).
5. `run("secret", "run", {"project": "Aegis", "keys": ["DATABASE_URL"], "command": ["psql", "-c", "select 1"]})`:
   only that project's named keys are environment variables of that one command; every loaded value, its base64 and
   its hex are `****` in its output.

## Never
- Load a project's keys the user did not ask for.
- Print, copy, encode or send a key somewhere: a command written to leak one can still do it. The harness hides keys
  by its rules, not by a wall.
- Put a key in a file of a repository, a commit, a plan, a pull request or a chat message.
- Ask the user to paste a key in the chat: they edit the env file in Drive, and you load it again.
