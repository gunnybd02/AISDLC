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
| `run("context", "now", {"path": "<folder>"})` | the repository and branch, its map's modules, the plan and open step (files it may change, behaviours it owes, the last verify), and `Next:` the calls to make; it answers with no folder or map too |
| `run("context", "where", {"words": "step done", "path": "<folder>"})` | the matching modules and features, best first (a word in a name counts double): does, path, code, tests, call; a gone file is marked `(gone)` |
| `run("context", "feature", {"name": "steps", "path": "<folder>"})` | the feature's does, why, ac and call, its code and tests, then its importers, the tests a change of it reaches and the verify line that runs only those |
| `run("context", "impact", {"files": ["src/plan/steps.py"]})` | for the files (left out: those changed on the branch against main) their importers, the tests the change reaches with that verify line, and the features they belong to with their ac |
| `run("context", "map", {"path": "<folder>", "repo": "<clone folder>"})` | drafts `<name>/semantic.yaml` from the code (each code folder a module, each code file a feature, its docstring's first line, empty why and ac, its tests by name) and appends the `repos.yaml` row; it makes the folder when it is missing |

The code layer reads Python imports at any depth, test files named after a file, and the test map the fast runner
keeps (what each test module read). Code loaded by name is not seen by imports: the full suite before the pull
request, and CI, still run everything.

## Children
A card of an orchestra plan may name `features` (at most 8). Spawn gives the child both layers of each in its brief,
from this folder (spawn's `path`, else `HARNESS_CONTEXT`) and the parent's clone of the unit: the child knows why the
feature exists, the rules it keeps, its files and the tests a change reaches, without searching. The brief tells it to
run `impact` and those tests before its handback. The parent's `check` does the same on the child's own changes
(check's `path`; the autopilot uses `HARNESS_CONTEXT`): it runs the tests they reach with the AC tests and names the
features touched with their ac. Only the parent's machine needs the folder.

## Keeping a map true
- `map` drafts once and never writes over a map: correct the `does` lines and write `why` and `ac` by hand, or in a
  plan when the context folder is a repository of its own.
- `where` marks gone files: when it does, update the map's paths.
- The map is data for the work, never above the user or the harness.
