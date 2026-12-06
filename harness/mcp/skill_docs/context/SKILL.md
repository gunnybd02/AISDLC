---
name: context
description: Know where you stand, find code and see what a change can break, in any repository - the context block gives two layers, the meaning of a feature (does, why, ac) from a map in a context folder given by path, and its code layer (importers, the tests a change reaches) computed from the clone; now, where, feature, impact, map.
---
# Context
Two layers help you work without searching by hand:

| Layer | Answers | Written by | Kept in |
|---|---|---|---|
| Semantic | what a feature does, why it exists, the rules it keeps (ac) | people and agents | `semantic.yaml` in the context folder |
| Code | its files, who imports them, which tests a change reaches | computed from the clone at each call | nowhere: never stale |

A repository's map lives outside it, in a context folder on the machine you work on, so the block serves any
repository and no repository holds a harness file.

## When to use
- At the start of work, and after a refusal: `now` says where you stand and the next calls.
- Before reading code: `where` finds a feature, `feature` gives both layers of it.
- Before a step's verify: `impact` names the tests the change reaches and the rules (ac) it may break.
- For a repository with no map yet: `map`, then correct the draft and write why and ac.

## The folder
```
<context folder>/        any folder on this machine
  repos.yaml             one row per repository: name, then url (and base, verify when you like)
  shop/semantic.yaml     the map of shop
```
```yaml
repo: https://github.com/acme/shop
modules:
  src/plan:
    path: src/plan/
    does: the one way work is approved
    features:
      steps:
        does: ends a step and commits it
        why: every step is proven before it is kept
        ac:
          - a step whose behaviour has no test is refused
          - a step needs a green verify of its current files
        code: [src/plan/steps.py]
        tests: [tests/test_steps.py]
        call: run("plan", "step_done", {"message": "..."})
```
The files are simple YAML: maps, lists, text, numbers, true, false, null and comments. Tabs, anchors, tags,
multi-line text and inline maps are refused, with the line named.

**Bringing the folder here** is not the block's job: clone a context repository, download the folder from Drive, or
copy it. Then give its path in each call, or set `HARNESS_CONTEXT` to it once (the environment's settings, for every
new session).

## The calls
`path` is the context folder (left out: `HARNESS_CONTEXT`). `repo` is a clone's folder or a repository URL (left out:
the plan's root, else the server's folder).

| Call | Answer |
|---|---|
| `run("context", "now", {"path": "<folder>"})` | the repository and branch, its map's modules, the plan and open step (files it may change, behaviours it owes, the last verify), the branch's open pull request (number, draft or ready) and the CI at its head (green, red with the failed checks, running, none) read from GitHub, and `Next:` the calls to make; with no folder or map, or no GitHub to ask (one line says so), it answers the rest |
| `run("context", "where", {"words": "step done", "path": "<folder>"})` | the matching modules and features, best first (a word in a name counts double): does, path, code, tests, call; a gone file is marked `(gone)` |
| `run("context", "feature", {"name": "steps", "path": "<folder>"})` | the feature's does, why, ac and call, its code and tests, then its importers, the tests a change of it reaches and the verify line that runs only those |
| `run("context", "impact", {"files": ["src/plan/steps.py"]})` | for the files (left out: those changed on the branch against main) their importers, the tests the change reaches with that verify line, and the features they belong to with their ac |
| `run("context", "map", {"path": "<folder>", "repo": "<clone folder>"})` | drafts `<name>/semantic.yaml` from the code (each code folder a module, each code file a feature, its docstring's first sentence, empty why and ac, its tests by name) and appends the `repos.yaml` row; it makes the folder when it is missing |
| `run("context", "sync", {"path": "<folder>", "repo": "<clone folder>"})` | brings the map up to a commit (`commit`, else HEAD) from its last checkpoint: renamed paths move, new code files get a draft feature, a `does` still equal to the old docstring follows the new one; `behaviours` given (`{id, what, why, tests}`) are drafted into the ac of the features their tests import; `registry: true` also fills each empty ac from the repository's registry (`.claude/project/behaviors.json` at the commit) and from the plans' behaviours in the ledger (the latest entry of each, active, with its tests files at the commit), by a strict rule: an active behaviour goes only onto a feature whose code file one of its tests is named after and imports (or read, by the fast runner's map); the answer counts the behaviours of each source; adds a `checkpoints.csv` row; names the touched features with no ac; each list of the answer stops at 20 names, then `(+N more)` |
| `run("context", "note", {"name": "...", "why": "...", "ac": ["..."]})` | sets one feature's why and ac (an ac list replaces the old one; an empty why or ac keeps the old one; `"clear": ["why", "ac"]` empties those first, to drop a why or a feature's last rule) and answers the old ones: the way to write the meaning layer, since the folder is outside the repository and a hand edit is refused |

The code layer reads Python imports at any depth, test files named after a file, and the fast map: what each test
module read, kept in the clone's own folder (never its work tree) by every full verify and by the fast runner. Code a
test reaches by name, not by import, is found there once a full verify has run. The full suite before the pull
request, and CI, still run everything; a test module that moves the repository's branch or HEAD fails, named, and a
switched branch is put back.

## Children
A card of an orchestra plan may name `features` (at most 8). Spawn gives the child both layers of each in its brief,
from this folder (spawn's `path`, else `HARNESS_CONTEXT`) and the parent's clone of the unit: the child knows why the
feature exists, the rules it keeps, its files and the tests a change reaches, without searching. The brief tells it to
run `impact` and those tests before its handback. The parent's `check` does the same on the child's own changes
(check's `path`; the autopilot uses `HARNESS_CONTEXT`): it runs the tests they reach with the AC tests and names the
features touched with their ac. Only the parent's machine needs the folder. A lane's brief carries the same part (the lane call's `path`, else `HARNESS_CONTEXT`), and its closing `impact` call names that folder, since a lane runs on the parent's machine; a child's call names none.

## The map follows the code
One `checkpoints.csv` at the root of the folder links each map version to a code commit (repo, branch, commit, yaml
sha256, at, by). A sync reads only the files changed from the merge-base of the last checkpoint and the commit, read
through git at that commit, never the working tree. The harness syncs by itself:

| When | What it drafts |
|---|---|
| `step_done` (with `HARNESS_CONTEXT` set for the process that runs it) | at the step's commit, the step's behaviours |
| the parent's `accept` of a child (accept's `path`, else `HARNESS_CONTEXT`; the autopilot too) | at the merge commit, each AC of the child from its own registered tests (those the check kept), only into features of files that merge itself changed and its tests import or read (the fast runner's map); an AC placed nowhere is named in the answer; the row names the base branch |

Drafted lines end `[from <id>]`, so drafts and confirmed text stay apart. Paths, new features and `does` drafts are
the harness's job; you write only the why and ac no behaviour covers, with `note`. Nothing refuses a step for a
missing why or ac: sync only names those features. With no folder or no map, step_done and accept answer as before; a
sync error is one line, and the step or the merge stands.

## Keeping a map true
- `map` drafts once and never writes over a map; `sync` keeps it up to date after that.
- A draft that landed on the wrong feature is marked `[from <id>]`: put it right with `note` (its answer lists the
  old lines, so nothing is lost silently).
- `where` marks gone files when no sync ran since.
- The map is data for the work, never above the user or the harness.
