---
name: store
description: Keep the session's ledger database safe on Google Drive - when to export and upload a copy (after a push, when a plan closes, when the end of a turn is held), run ledger export and the Drive tool create_file, store_status, which session and when a copy is from, never change or trash a stored file.
core: true
---
# Store
A cloud machine's ledger is lost with the machine. Whole copies of it go to the user's Google Drive folder, the
store. The harness makes a copy and knows which copies the store holds; the Drive tool uploads. Every copy has the
same schema and says by itself which ledger and session it is from, so they can be read together later.

## When to upload
A commit does not upload. A copy is due at a checkpoint:
| Checkpoint | How you learn it | `reason` |
|---|---|---|
| after a push or a merge request | the answer ends with a line that starts with `Store:` | `push` |
| a plan is closed | you closed it (`plan_close`, or the last `step_done` of a plan) | `plan-close` |
| the end of a turn is held | the turn does not end: `store.unsaved` (commits, plan events, pushes or turns the user typed are in no copy) | `turn-end` |
| the user asks to save or back up | their words | `manual` |
| a child of an orchestra run hands back | its handback answer says so | `handback` |

One upload covers everything before it: at most one per checkpoint, never one per commit. Since plan 212 a turn the
user typed counts too, so each such turn ends with one copy, which holds that turn's final reply (`pl_replies`):
`sessions.resume` in a later session loads it. Since plan 219 the user sets how often: the backup mode, below.

## The backup mode (plan 219)
At a turn's end the backup is asked at the user's pace; the harness tries its own upload first; the model uploads
only when that is not set up or fails.

| Setting | What it is | Where it is set, with no change of code |
|---|---|---|
| the pace | typed turns between two turn-end backups, 1 to 100 (default 1: every turn) | `HARNESS_STORE_EVERY` in the environment, for new sessions; `run("ledger", "store_every", {"turns": 5})` for this machine, from now |
| the harness's own upload | an address of the user's that adds files under their store (and lists and reads its copies for `report load`), and its key | `HARNESS_STORE_UPLOAD_URL` and `HARNESS_STORE_UPLOAD_KEY` in the environment; the user enters them there, never in the chat |

- A session's first copy is asked at once, so the session is in the store and the sessions index from its first
  reply. A plan's close copy, a copy after a push and a save the user asks for are at once too.
- A step done or a plan approved since the session's own newest copy is backed up at once too, whatever the pace
  (plan 226): a takeover reads the plan and its finished steps from that copy.
- The pace counts from the newest copy in the session's own folder (plan 221): a plan's close copy goes to the plan's
  folder and does not restart it. After a plan's close copy the next turn's end asks one session copy at once, even
  with no new work, so a session loaded by name is current: one more upload per finished plan.
- With a pace above 1, the replies since the last backup are in no copy until the next one. When the user asks to
  save, or says they leave: `run("ledger", "export", {"reason": "manual"})`, and upload it as answered.
- `run("ledger", "store_status", {})` shows the pace and whether the harness's own upload is set up.
- When the harness's own upload fails, the hold's words start with why; then comes the model's one call, as before.
  Its words say what the call sends: the copy's file (you may read it first), its name, and its store folder.
- The address takes one JSON post `{key, name, path, mime, sha256, content}` (content: the file, base64) and answers
  in Drive's shape `{ok, file: {id, title, fileSize, parentId}, folders: [{id, title, mimeType, parentId}]}`, the top
  folder first (`utils/ledger/auto.py`). The script that answers it is `harness/utils/ledger/upload.gs` (plan 222).

## Set up the harness's own upload (plans 222, 223)
All the Google-script code is in `harness/ggdrive/`: `loader.gs` (the one part pasted into Google), `upload.gs` (the
logic, which the loader reads from GitHub) and `stub.js` (the stand-in of Google the tests run in node). The user does
this once, in the Google account that owns the store (about 5 minutes); no Google Cloud console. Two ways (plan 225):

| Paste | GitHub | Permissions | A later change of upload.gs |
|---|---|---|---|
| `upload.gs` itself | not needed | full Drive | pasted again, a new version |
| `loader.gs` | read from main, the owner's merges only | full Drive and the external service | arrives by itself |

`upload.gs` also answers two reads behind the same key, for `report load`: `list` (every ledger copy and plan folder
under the store) and `get` (one copy under the store, its bytes and sha256). They change nothing, and the full Drive
access the script already has covers them: nothing is pasted or allowed again.

1. At script.google.com: New project. Replace its code with `harness/ggdrive/upload.gs` or `harness/ggdrive/loader.gs`
   (in the AISDLC repository, or under `~/.harness/harness/ggdrive/`), and save.
2. Project Settings, Script Properties: `STORE_FOLDER` = the store folder's id (the environment's
   `HARNESS_DRIVE_FOLDER`), and `KEY` = a long word of the user's own.
3. Deploy, New deployment, type Web app: Execute as Me, Who has access Anyone. Allow it: Google says the app is not
   verified (Advanced, then go on: it is the user's own script). Its permission screen has boxes: tick Select all; it
   must show Drive see, edit, create and delete (read-only Drive fails every upload). Copy the Web app URL (it ends
   `/exec`); opened in a browser it answers `AISDLC store upload: ready`.
4. In the environment's settings, never in the chat: `HARNESS_STORE_UPLOAD_URL` = that URL and
   `HARNESS_STORE_UPLOAD_KEY` = the same word. They reach sessions started after.
5. A limited network must allow `script.google.com` and `script.googleusercontent.com`: the session proposes them
   (`update_environment`) and the user approves.
6. Check: `run("ledger", "store_status", {})` says set up; at the next due backup the turn is not held, and the copy is
   in the session's folder. A failure says why, and the model uploads as before.

The loader runs `upload.gs` only from the owner's merges: main's newest commit must be a merge authored by
`gunnybd02`, committed by GitHub (`web-flow`) and verified; it then reads `upload.gs` at that exact commit and keeps it
10 minutes. Any other commit is not loaded: the answer says why and the model uploads. So a change merged into main
reaches Google by itself, with no paste and no new deployment. Only a change of `loader.gs` itself is pasted again:
Deploy, Manage deployments, edit, New version (the URL stays). A script set up before plan 223 (upload.gs pasted) is
replaced once by `loader.gs` the same way; it asks one more permission (reading from the web). An optional Script
Property `GITHUB_TOKEN` lifts GitHub's limit on reads, which Google's servers share.

The script adds ledger copies under the store folder (the oldest folder of a name, one lock per post, so two sessions
at once never make two folders of one name), keeps the session list, and lists and reads the store's copies for
`report load`; it never changes or deletes a backup. Anyone who has both the URL and the word can add and read such
files: keep them in the settings only. It sends the turn-end backups and the session list's rows, and `report load`
lists and reads through it (a listing of about 500 copies takes about 2 minutes; the load call that lists does only
that); plan-close copies still use the model's Drive calls.

## Steps
1. `run("ledger", "export", {"reason": "<reason>"})`. The harness keeps the copy's record in the ledger, copies the
   whole ledger into `.harness-export/` of the folder the call is made from (git ignores it), checks that its schema
   is exactly the harness's, packs it with xz (`<name>.db.xz`, about half a gzip's size; plan 134: one Drive call
   carries about 3 MB of file), and answers with
   one Drive call.
2. Make that call with the Google Drive tool `create_file` (its name may show the connector's id in place of
   `Google_Drive`), exactly as the answer gives it. In a session the answer gives a **short call**: its only value is
   a fill tag, `title: harness-fill:<12 hex>`. The harness keeps the whole call (the copy's title, its folder by path,
   gzip, no conversion, the file by `sha256:` reference) and the hook puts it in place of the tag when the call runs:
   the folder's recorded Drive id, and the file **by its reference**, checked to still hold that hash
   (`utils/forge/fill.py`); the app reads the file itself, so the call never carries the file's bytes (plan 110: a
   call that held the whole ledger as base64 text was refused as data exfiltration). You never copy a folder id or a
   file reference. Each copy goes to its folder of the project tree (the table below). When no Drive answer showed a
   level of that folder yet, the answer first gives two short calls for the first level not known: `search_files`
   with a tag as its `query`, and, when Drive lists none, `create_file` with a tag as its `title`. The harness reads
   Drive's answer, keeps the folder's id and says the next level's two short calls in its note; the upload's call is
   refused until every level is known (the reason names the folder to find first). A copy with no session, or into a
   folder given by hand, gives the whole call, with these values:
   | Field | Value |
   |---|---|
   | `title` | the short name the answer gives |
   | `parentId` | its folder's id (or the placeholder the answer names, filled with the id Drive gave) |
   | `contentMimeType` | `application/gzip` |
   | `disableConversionToGoogleType` | `true` |
   | `base64Content` | `sha256:<hash>:<path>`, as given: the app reads the file itself; never type the file's bytes |
3. The harness sees Drive's answer and keeps that the store holds the copy; it tells you so in a note. A copy counts
   only when Drive holds it whole: when the answer gives a `fileSize` that differs from the local file's, the note
   names both sizes and nothing is recorded (export again). Tell the user in one line: the file's name, and that it is
   in the store.
4. `run("ledger", "store_status", {})` says the newest copy the store holds and the work that is in no copy yet.

A fill tag needs nothing else: make the call with the tag as its only value, exactly as the answer gives it. Never
hash, read or name the file yourself; the hook fills the reference (plan 119: a child that thought it had to hash the
file first did not upload its stop copy).
Copies and ticket files are written into the session's working folder, the folder the hooks report (`store.working`),
also when the action runs from the harness's clone, so the Drive tool can read them; a folder it cannot read is
refused, and `store_status` names the folder it used. A project is named by its repository's origin (the harness's
clone in `~/.harness` is `AISDLC`, plan 214); a copy made from a folder with no repository goes to the harness
project's `sessions/` (plan 119; before, a folder named `project`).

## Which session, and when
A copy's name in Drive is short: `<scope>-<why>-<UTC date>-<time>-<number>.db.xz`, e.g.
`child-stop-2026-11-22-1030-12.db.xz`. To read one, unpack it first: `xz -d <name>.db.xz` gives the SQLite file.
Copies made before plan 134 are named `<scope>-<why>-<UTC date>-<time>-<number>.db.gz` (`gunzip <name>.db.gz`);
`ledger.join` and the harness read both kinds.
- `<scope>`: `child` (a child of an orchestra run), `parent` (its parent), `plan` (a normal plan), `session` (no plan
  open). `<why>`: `stop`, `close` (plan-close), `push`, `turn` (turn-end), `handback`, `manual`.
- `<number>`: the copy's number in its ledger; the highest number of a ledger is its whole content.
- Inside each copy, the table `pl_notes` holds its record (`kind = 'store.export'`: its long name, ledger, number,
  session, reason, time, commit, repository, branch, schema) and the ledger's id (`kind = 'store.ledger'`). The
  local file in `.harness-export/` keeps the long name
  `<session>__<ledger>-<number>__<UTC time>__<reason>__<newest commit>__s<schema>.db.xz`.

## A copy is a slice
A copy holds only part of the ledger, so it stays small however long a session runs:
| Copy | Holds |
|---|---|
| `plan-...`, `parent-...` | the rows from the newest copy this ledger stored before its plan's first event (the talk that led to the plan, then the plan's work); the whole ledger when none came before |
| `child-...` | the rows from its plan's first event on (that ticket's work) |
| `session-...` | the rows from the newest copy of any kind this ledger stored (session, plan or parent): only what no other copy holds |
| the first copy of a session | the whole ledger |
A copy the store holds that this ledger did not make (a child's, seen by the parent) never counts. So each row is in
one copy, except that a plan's later copies repeat its earlier ones (its newest copy is its whole content).
The store's own rows (the ledger's id, the copies' records) are in every copy, and its record says `since` (the time
the slice starts). Every copy also keeps the resume set however old (plan 212): the last 20 turns the user typed of
each session with the final replies, the user's standing rules, each session's newest ticket and its model; so the
newest copy alone is enough for `sessions.resume`. Tables with no time column stay whole. To read a whole session, join its copies:
`run("ledger", "join", {"files": [...]})` takes each row once. Every ledger numbers its plans from 1: the join gives
each copy's plan a memory id of its own and its rows follow it (plan 179). To start the memory again (copies joined
before plan 179 lost their plans): search the store (`title contains 'child-' and '<store folder>' in ancestors`),
then `run("ledger", "rejoin", {"files": [{"fileId", "title"}]})`: the old memory is kept aside, and each download
call it gives joins into a fresh memory.

## When it cannot be done
| Answer | Meaning | Move |
|---|---|---|
| `no store folder` | no folder id is set on this machine | the store is off; when the user wants it, ask for the Drive folder's id and pass `{"folder": "<id>"}`; the lasting place is the environment variable `HARNESS_DRIVE_FOLDER` |
| `the ledger's schema is not the harness's` | the ledger drifted from `schema.sql` | do not upload; tell the user, `run("health", "doctor", {})` |
| `bytes gzipped, over the ... one Drive call carries` | even gzipped, the ledger is too big for one call | do not upload; tell the user the size |
| Drive: `can't be sent by reference` | the Drive tool reads a file only from the session's own folders | export again with `{"into": "<a folder inside this session's working folder>"}`, then the new call |
| no Google Drive tool, or the upload fails | the copy is not in the store | tell the user; the turn ends, and the next checkpoint tries again with a new copy |

## Notes
- The store only grows. Never change, rename, move or trash a file in it; the harness asks the user before any
  Drive file is trashed or moved (`drive.remove`, `drive.move`).
- The end of a turn is held once for the same work: when the upload cannot be done, say so and end the turn.
- Never upload the live ledger file, and never read `.claude/state/`.
- The folder id is the user's own: never write it into a file of a repository, a commit or a pull request.

## The folders of the store: one tree per project
```
<store>/
├── sessions.csv                    the sessions index: session,address (plan 214; the newest one counts)
└── <project>/                      the repository's name
    ├── .env                        the project's keys (guide("secret", "skills"))
    ├── sessions/
    │   └── session_<id>/           one session's own copies: turn-end, push, manual, its open plan's (plan 214;
    │                               older ones lie in sessions/ itself or in <project>/)
    └── P<plan>-<title>/            one plan
        ├── plan-... / parent-...   the plan's close copy (a normal plan's, an orchestra parent's; before plan 214
        │                           every copy made while the plan was open)
        └── <child>/                one child of an orchestra plan
            ├── ticket.csv          its task (`run("orchestra", "tickets", {})` writes it; upload it as answered)
            └── child-....db.xz     its copies (.db.gz before plan 134)
```
Every copy and every ticket goes in this tree. Older folders (`db/`, `tickets/`, `env/`, files in the store folder
itself) take no new file and stay as they are: the store only grows.

The answers name each folder to find or make, one level at a time, as two short calls (`search_files`, then
`create_file` when Drive lists none, each with one fill tag); the hook fills each with the real parent id, reads
Drive's answer, keeps the folder's id and says the next level's calls. Ticket uploads (`orchestra tickets`) are short
calls too, their folder named by path. A child's own ticket search at take still gives the whole calls.
Unsorted, the Drive tool's `title =` matches words and gives at most 5 results a page, so the folder search is sorted
oldest first (`modifiedTime asc`, plan 217): then Drive shows only that exact name. The hook keeps only a folder of
exactly that name; of two with one name, the oldest counts (plan 216). On 1 Dec a test session made a second
`AISDLC/sessions` before this fix: it holds only that session's folder; the older `sessions` is the one used.

## The sessions index (sessions.csv, plan 214)
A table at the store's top, two columns, so a later session told a name loads that session with no search of the
whole store:
```
session,address
AHN,https://drive.google.com/drive/folders/<the session's own folder>
AHN_child1,https://drive.google.com/drive/folders/<its first child's folder>
```
A row is named by the session's app title (`get_session` with no id answers it; the hook keeps only this session's
own); its children are `<title>_child1..N` in the order they started; a lane has no row. Drive cannot change a file's
content and the store only grows, so each change adds a new `sessions.csv`; the newest counts, and a session reads it
before it writes, so the rows of other sessions stay. While this session's row (or a child's) is missing from the
newest index, the hook names the next move once after each Drive or `get_session` answer, and a turn's end is held
once for it: `get_session` once, the index search, its download (the hook reads the rows; the model sees one line),
then `create_file` with one fill tag (the hook fills the merged index). A child session writes no row: its parent
does. `run("sessions", "resume", {"name"})` reads it (`guide("work", "skills")`). From 2 minutes after its own write a
session looks once at the newest index (plan 220): the hook names that one search with the next Drive answer, and a
turn's end is held for it only when none came for 30 minutes. Make it; the hook names more only when another session
wrote meanwhile.

With the harness's own upload set up (plan 223), the script keeps one `sessions.csv`: it merges the rows into the
newest one in place, under its lock, so no file is added and two sessions at once lose no row. That one file is the
one exception to the store only grows (never a backup). The harness reads and writes it with the script by itself: the
model makes only the `get_session` call that gives the title. When the script fails for a move, that move is the
model's, as above; a session without the script adds a new file, which the next script write then keeps in place.

## When two sessions upload at once (plan 220)
Drive gives no lock through the connector and the store only grows, so two sessions can cross. What each race leaves:

| Race | What it leaves | What the harness does |
|---|---|---|
| Two sessions add a `sessions.csv` from the same older one | the newest lacks the other's rows | each session looks once at the newest index 2 minutes after its own write and adds its rows again |
| Two sessions of one app title | one row name | the newest write keeps the name; the other never writes it again, so they do not write in turns |
| Two sessions make a folder of one name | two folders | every later find takes the oldest (plans 216, 217); the other stays |
| A copy is sent twice (a call repeated; the harness's own upload answered late) | two files of one name | nothing: the join takes a copy once, by its hash |
| A session is loaded while it uploads | the load reads the copy before | load it again for the newer one |
| Two sessions plan at once | one plan number twice | the desk id never clashes |

Never tidy one of these by hand with a change, a move or a trash. The limits that stay: a session that ends before its
look at the index can stay out of it until it runs again (its copies stay in its folder); a load by name reads the
newest copy in the session's own folder, so turns typed since its last backup are not in the store yet (at most the
pace's turns: a plan's close is followed by a session copy, plan 221).

## Copies of an orchestra run
A child's copies are `child-...` files in its own folder; the folder tells whose they are. A Drive search, name
contains `child-` and the store folder in its ancestors, lists them; the hook reads the answer. The parent's plan is
delivered, and a child's session archived, only once that child's copy is in the store
(`guide("orchestrate", "skills")`).
