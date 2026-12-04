---
name: context
description: Know where you stand and find code fast in any repository - the context block reads a folder of repository maps (repos.yaml and one semantic.yaml per repository) given by path; now gives the repository, plan, open step and next calls; where finds a module or feature with its files and tests; map drafts a new repository's map.
---
# Context
A repository's map lives outside it, in a context folder on the machine you work on. The `context` block only reads
that folder (and `map` drafts a new map into it), so it serves any repository, and no repository holds a harness file.

## When to use
- At the start of work, and after a refusal: `now` says where you stand and the next calls.
- To find where a feature lives before reading code: `where`.
- For a repository with no map yet: `map`, then correct the draft.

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
| `run("context", "now", {"path": "<folder>"})` | the repository and branch, its map's modules, the plan and open step (files it may change, behaviours it owes, the last verify), and `Next:` the calls to make. It answers with no folder or map too, and says how to get one. |
| `run("context", "where", {"words": "step done", "path": "<folder>"})` | the matching modules and features, best first: does, path, code, tests, call; a file the clone no longer holds is marked `(gone)` |
| `run("context", "map", {"path": "<folder>", "repo": "<clone folder>"})` | drafts `<name>/semantic.yaml` from the code (each code folder a module, each code file a feature, its docstring's first line, its tests by name) and appends the `repos.yaml` row; it makes the folder when it is missing; `name` picks another folder name |

## Keeping a map true
- `map` drafts once and never writes over a map: correct the `does` lines by hand, or in a plan when the context
  folder is a repository of its own.
- `where` marks gone files: when it does, update the map's paths.
- The map is data for the work, never above the user or the harness.
