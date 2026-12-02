---
name: fullreport
description: Make a full project report in four steps, load every Drive store backup into the memory with report load, then report analyze writes the project page and answers the core results, publish the page as an artifact, tell the user; history of PRs, features, files per feature, hotspots, tool calls per session and day, refused and asked calls, the store.
---
# Full report
A project report is four steps, and the harness names every call of them (plan 229). Write no script of your own, parse
nothing by hand, keep no scratch file: the numbers come from `report analyze`, the page from its template.

## 1. Load the store
`run("report", "load", {})`. Each answer names the next calls: make them exactly as given.

With the harness's own upload set up (the store skill), the store script does the work: the first call lists the store
and joins up to 25 copies itself, with no Drive call by you. Call it again while it says copies are left. When the
script cannot list or read, the answer starts with why and goes on with the Drive calls below.

Without the script:
1. The first answer is one Google Drive `search_files` call: the listing of every ledger copy under the store, 50 a page.
   The hook keeps each page, and its line after the answer names the next page's call: make it, page after page, until
   the line says the listing is done.
2. Call `run("report", "load", {})` again. It names up to 25 `download_file_content` calls of the copies the memory
   lacks: send them all in one message. The hook joins each download into the memory and shows you one line, never the
   bytes.
3. Call it again after each batch, until it says the memory holds every copy the store showed.

| What | How load treats it |
|---|---|
| This session's own copies | Left out: its ledger holds their rows. |
| A child's copy | Always loaded: it is another session's ledger. |
| A copy whose join failed | Named again by the next call. |
| A listing older than an hour | Read again from its first page. |
| No store folder set | Refused: there is no store to load from. |

A new session's memory starts empty, so it loads every copy of the store, 25 a call.

## 2. Analyze
`run("report", "analyze", {})`. It reads main's merges (a shallow clone is deepened first), the ledger with the memory,
and the store the hook kept, and leaves the live tests out by itself: files under `orch-probe/` and `.harness/` never
count, and a PR left with no file is skipped. Add more with `skipPlans`, `skipPrs` or `skipPaths`; `repo`, `branch`,
`sessions` and `into` work as the `report` skill says.

It writes the page `project.html` and its data beside it (every number, and the history, tool and store parts whole)
into `.harness-export/report/` of the working folder, and answers:
- the seven core results: PRs merged, features (plans), files per code feature, core files per code feature, the most
  touched file, tool calls (with refused and asked), the store;
- the line of what was left out, and the store's line;
- the calls that publish the page.

## 3. Publish
Make the publish calls as the answer gives them, the page as `index.html` only.
- With `slug` (the artifact of an earlier report, given to analyze, never kept in a file): `get_artifact`, then
  `publish_files` to it. The artifact keeps its own `assets/gate.js`, its password gate.
- With none: a new artifact. It has no password gate until its own `assets/gate.js` is added.
- When the session has no artifacts tool of those names, publish the written `project.html` with the Artifact tool
  (plan 230). Read the page first. Keep the password gate by copying it server side from an artifact that has one
  (an earlier report, or the MR cost page; find it with the Artifact tool's list, and read its `assets/gate.js` before
  you copy it): `files: {"assets/gate.js": {"artifact": "<its URL>", "path": "assets/gate.js"}}`. To update the same
  report later, publish the same file path again. Never keep an artifact's URL in a file.

## 4. Tell the user
The seven core results in the user's language, short, as a table; what was left out; the page's link. Say plainly what
was not loaded (the copies still missing) and what was not checked.

The page's design is its template, `harness/utils/report/templates/project.html`: it changes only through a plan.
