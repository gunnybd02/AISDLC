---
name: secret
description: Use the user's own keys (database passwords, SSH keys, Docker logins, any secret a command needs inside the container) without reading them, one project at a time - when the user asks, load env/<project>.env of the Drive store with secret.expect and one Drive download, list keys with secret.keys, run a command with a project's keys with secret.run, its output masked.
---
# Secret
The user keeps one env file per project in the `env` folder of the Drive store (the folder `HARNESS_DRIVE_FOLDER`
names): `env/AISDLC.env`, `env/Aegis.env`... The harness keeps each project's keys in its own space in its state
folder, which the shell, Read, Grep and Glob never open. You use a key by project and name; you never see its value.

**Nothing loads by itself.** A session starts with no key. Load a project's keys only when the user asks for them.

## Which key goes where
| Key | Where | Why |
|---|---|---|
| HTTPS API token (OpenAI, Jira, Slack...) | the environment's network secrets (a secure card) | the proxy adds it outside the container: a real wall |
| GitHub | the GitHub connection | the proxy adds it already |
| a secret used inside the container (database, SSH, Docker, a CLI's password) | `env/<project>.env` in the Drive store, used by `secret.run` | hidden by the harness's rules |

## The env file of a project
One `KEY=value` per line. A key is used only by the programs a `# use KEY: <programs>` line names. A project's name is
letters, digits, `-` and `_`. The template is `env.example` in the root of the Drive store:
```
# Copy this file to env/<project>.env in the Drive store, then fill in the values.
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
1. Find the file: the Drive tool `search_files` with `title = 'env' and parentId = '<store folder id>'` gives the env
   folder; then `title = '<project>.env' and parentId = '<env folder id>'`.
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
