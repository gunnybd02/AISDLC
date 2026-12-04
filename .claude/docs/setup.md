# Setup: the harness in every session

The one place to set the harness up so that every cloud session runs under it by itself, backs itself up to your
Google Drive, and can be loaded again later. Do it once, in this order. The names of every setting are in
`.env.example` at the repository root. No real id, address, key or token goes in a file, a commit or a chat: only in
the settings named below.

| Part | Where | Time | Needed for |
|---|---|---|---|
| 1. The store folder | Google Drive | 1 min | backups, report load, session resume |
| 2. The cloud environment | claude.ai, the environment's settings | 5 min | the harness in every session |
| 3. The store script | script.google.com | 10 min | backups and loads with no model call |
| 4. The GitHub token | github.com | 2 min | the store script never refused by GitHub |

## 1. The store folder (Google Drive)

1. In Google Drive, make one folder for the store (any name, for example `AI-WORKER`).
2. Open it; its address ends `.../folders/<id>`. That `<id>` is `HARNESS_DRIVE_FOLDER`.
3. The harness makes everything inside it: one folder per project, `sessions/`, one folder per plan, `sessions.csv`.
   The store only grows: never move, rename or delete a file in it by hand.

## 2. The cloud environment (claude.ai)

Open a session, then the cloud environment menu in its title bar, then **Edit**.

**Setup script** (runs as root each time a fresh machine is built; it takes the newest main of the harness):
```bash
# Install the AISDLC harness (hooks + MCP tools) for every session, from the latest main.
rm -rf "$HOME/.harness"
git clone -q --depth 1 https://github.com/gunnybd02/AISDLC "$HOME/.harness"
python3 "$HOME/.harness/harness/entry/install.py"
```
`install.py` writes the harness's hooks into `~/.claude/settings.json`, registers its MCP servers (`harness` and
`fallback`) in `~/.claude.json`, allows its own CLI, and copies the core skills (`work`, `refused`, `store`,
`harness-dev`) into `~/.claude/skills`. `--uninstall` takes it all out again.

**Network**: Limited, with package managers allowed, and these allowed hosts:

| Host | Why |
|---|---|
| `script.google.com` | the store script's address |
| `script.googleusercontent.com` | where Google answers the script's posts |

GitHub needs no entry: the session reaches it through its own GitHub connection.

**Environment variables**: the four of `.env.example`:

| Name | Value |
|---|---|
| `HARNESS_DRIVE_FOLDER` | the store folder's id (part 1) |
| `HARNESS_STORE_EVERY` | `1` (a backup after every message you type) |
| `HARNESS_STORE_UPLOAD_URL` | the store script's web app address (part 3, step 6) |
| `HARNESS_STORE_UPLOAD_KEY` | the same long word as the script's `KEY` (part 3, step 3) |

**Connectors** (claude.ai settings): **GitHub** connected, with the Claude GitHub App installed on the repository, and
**Google Drive** connected. Drive is the fallback: when the store script cannot be used, the model uploads with it.

A change of the variables or the network reaches the sessions started after it, not the ones already running.

## 3. The store script (script.google.com)

The script runs in your own Google account. It only adds and reads ledger copies under the store folder, and it runs
code only from a verified merge you made on main (`harness/ggdrive/loader.gs` explains the check).

1. **New project** at script.google.com (for example `AI-WORKER-SYNC`). Replace the code of `Code.gs` (`Mã.gs`) with
   all of `harness/ggdrive/loader.gs` from the repository. Never paste `upload.gs`: the loader reads it from GitHub,
   so every later change arrives by itself.
2. **The manifest**: Project Settings (⚙ Cài đặt dự án), tick *Show "appsscript.json" manifest file in editor*, open
   `appsscript.json` and replace it with:
   ```json
   {
     "timeZone": "Asia/Ho_Chi_Minh",
     "dependencies": {},
     "exceptionLogging": "STACKDRIVER",
     "runtimeVersion": "V8",
     "oauthScopes": [
       "https://www.googleapis.com/auth/drive",
       "https://www.googleapis.com/auth/script.external_request"
     ],
     "webapp": {"executeAs": "USER_DEPLOYING", "access": "ANYONE_ANONYMOUS"}
   }
   ```
   Both scopes are needed: full Drive (add and read copies) and external requests (read GitHub).
3. **Script Properties** (Project Settings, Script Properties):

   | Property | Value |
   |---|---|
   | `STORE_FOLDER` | the store folder's id (part 1) |
   | `KEY` | a long word of your own; make one on your computer: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
   | `GITHUB_TOKEN` | the token of part 4 |

4. **Allow it once**: add at the bottom of the code
   ```js
   function testFetch() {
     Logger.log(UrlFetchApp.fetch('https://api.github.com').getResponseCode());
   }
   ```
   save, pick `testFetch` in the function list next to Debug (Gỡ lỗi), click Run (▷ Chạy), and allow every permission
   (Advanced, Go to the project, Allow). The log shows `200`. You may delete the three lines after.
   Run `testFetch`, not `doGet`: `doGet` hides its errors, so its run shows nothing.
5. **Deploy**: Deploy (Triển khai), New deployment, type **Web app**, Execute as **Me**, Who has access **Anyone**,
   Deploy.
6. **The address**: copy the Web app URL (it ends `/exec`) into `HARNESS_STORE_UPLOAD_URL` (part 2). Opened in a
   browser it answers `AISDLC store upload: ready (main <commit>)`.

Later, only a change of `loader.gs` or `appsscript.json` needs Google again: paste it, then Deploy, Manage
deployments, the active deployment's pencil, Version **New version**, Deploy. The address stays. Never make a new
deployment for a change: a new one has a new address, and the environment keeps calling the old one.

## 4. The GitHub token (github.com)

The loader asks GitHub's API which commit main is at. With no token, Google's servers share GitHub's limit of 60
calls an hour with every other Apps Script user, and GitHub sometimes answers 403. A token gives the script its own
limit (5,000 an hour). The repository is public, so the token needs no permission.

1. GitHub, your avatar, Settings, Developer settings, Personal access tokens, **Fine-grained tokens**, Generate new
   token.
2. Name `AI-WORKER-SYNC loader`; expiration as you like; Repository access **Public repositories (read-only)**;
   no permissions. Generate, and copy it (shown once).
3. Put it in the script's Script Properties as `GITHUB_TOKEN` (part 3, step 3). No new deployment.

When it expires, GitHub answers 401 and the backups fall back to the model's Drive call: make a new one the same way.

## 5. What every new session then does by itself

- The machine's setup script installs the newest main (part 2).
- At its start the harness brings itself up to date when the new code's doctor is clean, records the session, copies
  the core skills, and says which release runs: `The harness is up to date: main <commit>, release <id>`.
- Every tool call is judged by its hooks; work passes only through an approved plan (`/work`).
- At a turn's end it makes a copy of the session's record and sends it through the store script; only if that fails
  does it ask the model for one Drive call, with the reason. A plan's close, a finished step and an approval are
  backed up at once, whatever the pace.
- A later session loads it by name: `run("sessions", "resume", {"name": "<its title>"})`.

## 6. Checks

| Check | Expected |
|---|---|
| A new session's first note | `The harness is up to date: main ...` and the core skills listed |
| `run("ledger", "store_status", {})` | the store folder set; the pace; `The harness's own upload: set up` |
| The script's address in a browser | `AISDLC store upload: ready (main <commit>)` |
| `python3 ~/.harness/anchor.py doctor` | `0 errors` |
| `run("report", "load", {})` | `Listed through the store script: ...`, then copies loaded with no Drive call |
| A pull request on GitHub | its `tests` check runs and turns green before `plan.merge` merges it |

## CI and the protected main

GitHub runs `.github/workflows/harness.yml` on every pull request and every push to main: the whole suite, then the
doctor. main is protected (Settings, Branches): it changes only through a pull request whose `tests` check is green,
admins too, so a change made outside the harness is tested before it lands. `run("plan", "merge", {"pr": n})` waits
for that check. A red check: read its log on the pull request, fix in the branch, push again.

## 7. When something fails

Every failure of the store script falls back to the model's Drive call, so no backup is lost; the turn's end note
starts with the reason.

| What you see | Why | Fix |
|---|---|---|
| The address answers `AISDLC store upload: ready` with no `(main ...)` | an old pasted `upload.gs` is deployed, not the loader | part 3, steps 1 and 2, then a new version |
| `the loader: You do not have permission to call UrlFetchApp.fetch` | the account never allowed external requests | part 3, steps 2 and 4 (`testFetch`), then a new version |
| Fixed in the editor, the address still fails | `HARNESS_STORE_UPLOAD_URL` names another, older deployment | copy the active deployment's URL into the setting; start a new session |
| `the loader: GitHub answered 403 for /repos/.../commits/main` | GitHub's shared limit for calls with no token | part 4 |
| `the loader: GitHub answered 401` | the token is wrong or expired | a new token, part 4 |
| `main's newest commit is not ...: not loaded` | main's newest commit is not your verified merge (a direct push) | merge through the harness (`run("plan", "merge", {"pr": n})`) |
| `wrong key` | the setting and the script's `KEY` differ | make them the same word |
| `report load` stops at 60 s (`timed out`) | a listing of about 500 copies takes about 2 minutes | call it again: the listing finished in the background and is kept |
| A child or test session cannot make a Drive folder | Claude Code's own safety check refused the call | the parent or the user uploads; not a harness error |

## On your own computer

Clone the repository and run `python3 <clone>/harness/entry/install.py` once (or start Claude Code in the clone).
The optional settings of `.env.example` (`HARNESS_LEDGER`, `HARNESS_FORGE`) are for a computer only.
