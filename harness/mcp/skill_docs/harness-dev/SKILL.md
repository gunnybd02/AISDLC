---
name: harness-dev
description: Develop the harness itself, one workflow in one file - gather context with the folder map, plan, add a rule, detector, action or skill, tests and doctor, commit, pull request, merge, publish a release, update sessions, the install.
core: true
---
# Harness dev
The whole way of a change to the harness, from reading to the release. It follows `code(skill="work")`; this
file adds what is special about the harness. Python 3.13, standard library only, every `.py` file ASCII.

## 1. Gather context
```
anchor.py           the one file Claude Code runs; written only with the user's word
.mcp.json           the MCP server of this repository (calls the anchor)
harness/            the code (a release is a copy of it)
  entry/            the doors: hook, mcp_server, cli, doctor, install, session_start
  hooks/            hook JSON in and out, the answers of a form; decides nothing
  gear/             translate/ -> detect/ -> decide/arbiter.py, rule rows in rules/*.json
  mcp/              server/, tools/ (code), actions/, skills/ (library), skill_docs/ (texts)
  assemble/         engine/ (connects the blocks) and pipelines/ (which gears run)
  utils/            shared code with no policy: contracts, ledger/, plan/, shell/, git/, gateway/, maint/, context/
  nets/             the rules of the tree, run by the doctor
  tests/            tests/<block>/test_<module>.py, plus nets/, e2e/ and features/ (a feature across blocks)
.claude/            the home
  settings.json     the hooks of this repository (call the anchor)
  project/          the behaviour registry
  docs/             architecture.md, handover.md, the specs; not part of a release
  state/            the ledger and the releases; closed to every tool
```
The run of a call: Claude Code -> `anchor.py hook` -> `entry/hook.py` -> `assemble/engine/build.py` -> `hooks/io.py`
(JSON to an event) -> translators (facts) -> detectors (findings) -> `gear/decide/arbiter.py` (the verdict, from the
rule rows) -> the answer. A broken harness exits 2, which blocks the call.

Read `.claude/docs/architecture.md` for the part to change, and what was built with `lookback_read.built()`:
each merged pull request's own description, newest first (`.claude/docs/handover.md` holds the history up to #411 and
no longer grows: never add a row to it). `health_read.items()` lists what each block declares.

## 2. Plan
As in the `work` skill: present, ask the form, wait for "Approve". Work on a branch, never on `main`: the approval
makes it (`plan/p<N>-<hex>`) when the home is on `main`. Name the test
file of each change in the plan. `anchor.py`, `.claude/settings.json` and `.mcp.json` are written only with the
user's word: name the change in the plan, and Claude Code asks the user before each write. Work in the home clone
(`~/.harness` in the cloud), and name this repository in the plan with its suite:
```json
"repos": {"harness": {"url": "https://github.com/gunnybd02/AISDLC", "verify": ["{python}", "harness/tests/parallel.py"]}}
```
The home's working files outside `harness/` are read by the release in force: never delete or break one before a
release that no longer reads it is in force.

Plan text and commands that hold the word git as a word of their own (a plan's points, a `grep` pattern) are read as
git run by another program and refused: write "a push", "the branch", or use the Grep tool. Run the suite through
`anchor.py cli verify`, not `python3 -m unittest`. A harness plan names the parallel runner as its repo's verify
(above): every test module on every core, about 70 s instead of about 4 minutes in one process. CI runs the same
parallel suite and the doctor on every pull request and every push to main (`.github/workflows/harness.yml`).
In auto mode a command the reader cannot see whole is checked after it ran (`utils/shell/after.py`, the rows
`shell.after`, `plan.outside_after`, `plan.none_after`, `stop.outside`); in the other modes it asks the user. The hook
(`entry/hook.py`, standard library only) keeps its own copy of the secret shapes of `utils/ledger/mask.py` for the
trace while the guards are off; `tests/utils/test_grant.py` keeps them equal.

A step is one concern: the plan's answer notes each step over 8 code files (`utils/plan/size.py`; tests and docs are
not counted). It is a note, never a refusal: split the step when it holds more than one concern.

## 3. Build
Write the test first: `harness/tests/<block>/test_<module>.py`, named after the module it tests; a feature that spans
blocks is tested whole in `harness/tests/features/test_<feature>.py`. Test what the code does, not the sentences of a
doc (the `doctext` net).

Every function says what it takes and gives (the `hints` net): a type hint on each parameter and return, and a
docstring. One line is the default; add `Args:`, `Returns:` and `Raises:` only when a parameter, the result or an error
needs words the hints do not give. No history in code: no plan numbers in docstrings or comments (the `history` net);
the pull request's What changed part keeps it. Touch it, clean it: a step that changes a source file owes the rewording
of the notes it still holds (`utils/plan/clean.py`; `step_done` names the file). Name the data with `utils/shapes.py`
(`ApprovedPlan`, `Ticket`, `Receipt`, `PlanStore`...); a dict that recurs gets a new name there. Start each module
with `from __future__ import annotations`.

**A rule** (the harness refuses, asks about or sees a kind of tool call)
1. The fact, when no translator gives it yet: a class on `Translator` (`utils/contracts.py`) in
   `gear/translate/`. `translate(event)` returns a dict of facts. Each fact has one giver.
2. The finding: a class on `Detector` in `gear/detect/`. It reports, it never names a verdict.
   ```python
   class NoTabs(Detector):
       def detect(self, event, facts):
           return [Finding("style.tab", facts["path"])] if facts.get("has_tab") else []
   ```
3. One line in `gear/__init__.py`:
   `{"kind": "detector", "name": "no_tabs", "ref": "harness.gear.detect.style:NoTabs"}`, and its name in
   `assemble/pipelines/base.json`.
4. The row in `gear/rules/` (`place.json`: edits, reads, the shell; `git.json`: git and commits):
   ```json
   {"finding": "style.tab", "verdict": "refuse", "why": "<what to do instead, for the model>",
    "test": "harness/tests/gear/test_style.py#test_a_tab_is_refused"}
   ```
   The verdict is `allow`, `ask` or `refuse`; the strongest wins. A row whose test does not exist does not load; a
   finding with no row asks the user. Add the finding to the `refused` skill.

**An action** (a function of `hx` the model calls in a script of the `code` tool, in the group `<block>_read` or `<block>_write`)
1. A class in a file of `mcp/actions/`, listed in that file's one literal `ACTIONS`:
   ```python
   ACTIONS = [("notes.list", "List")]

   class List(McpAction):
       block, name, effect = "notes", "list", READ
       summary = "The notes of the session, newest first"
       args_schema = {"type": "object", "properties": {"limit": {"type": "integer"}}, "required": []}
       needs = ("ledger",)

       def run(self, ctx, args):
           return "..."
   ```
   `needs` names ports of `ACTION_PORTS` (`assemble/engine/ports.py`); `run` returns text; `ActionError` says no.
2. A `write` action needs its row in `gear/rules/actions.json` (`"finding": "action.<block>.<name>"`, verdict
   `allow`), or it never runs. A `read` action is never judged. The doctor checks both sides (plan 230): a write action
   with no row, or a row naming no write action, is an error. There is no list to pin.
3. Logic of more than a few lines goes to `utils/`.

**A skill** (a text for the model)
1. `harness/mcp/skill_docs/<name>/SKILL.md`, starting with a frontmatter of `name` (the folder's) and
   `description` (one line, in the words someone would search with: `code(search=...)` ranks by them).
2. A skill every session needs adds `core: true` to its frontmatter: the install and each session start copy it to
   `~/.claude/skills/<name>/SKILL.md` (`utils/maint/skillcopy.py`), so Claude Code lists it. Keep core skills few;
   one kind of job stays under `code(search=...)` and `code(skill=...)`.
3. One kind of work per file, whole, top to bottom; 300 lines at most. Write calls as the model makes them; the
   doctor refuses a skill that names an action, a block or a skill that is not there.

**A watcher** (the hook reads a form's answers or a tool's answer after the call): a function in `utils/`, and one
row `(function, shape)` in `assemble/engine/watchers.py` (`PROMPT` or `AFTER`, in the order they run); never a line
in the runner.

**A one-use pass** (the user's Allow to one form, used by one run): `utils/passes.py` (`grant`, `free`, `take`,
`use`), never its SQL again. A query two modules need gets one owner (the `sql` net).

**Layers inside utils** (the `layers` net): a package imports only itself and lower layers. Lowest first: the files
right in `utils/` and `secret/`; `shell/`, `gateway/`, `git/`, `maint/`; `ledger/`; `forge/`; `plan/`; `sessions/`;
`orchestra/`; `report/` and `context/` (both only read the rest). A function a lower package needs moves down to its
owner; a new package takes its place in the net's `ORDER`.

**Other**: a shell door for the user is in `assemble/engine/cli_wire.py` and its `cli_*.py` files; code two blocks
share goes to `utils/`, with no policy in it.

## 4. Check
From the repository root: `python3 -m unittest discover -s harness/tests -t .` passes (or, faster,
`python3 harness/tests/parallel.py`: the same tests on every core) and `python3 harness/entry/doctor.py` says
`0 errors`. The doctor runs the nets:

| Net | Rule |
|---|---|
| `layout` | a file is only where `harness/nets/layout.json` allows |
| `imports` | `hooks`, `gear`, `mcp` import only themselves and `utils`; `utils` imports no block; `assemble` connects; `entry` imports only `assemble`, inside `main()` |
| `layers` | inside `utils`, imports point down the layers; the upward ones left stay exactly at the net's budget |
| `size` | a `.py` file has at most 400 lines of code (docstrings not counted) and 700 in all, a `.md` file at most 300 |
| `history` | plan-number notes in the source stay exactly at the net's budget |
| `sql` | SQL texts written in two or more source files stay exactly at the net's budget |
| `doctext` | tests that check the wording of a doc or skill stay exactly at the net's budget |
| `verdict` | the verdict words appear only in `gear/decide/arbiter.py` and `utils/contracts.py` |
| `bridges`, `entry` | no file only passes names on; an entry script imports only the standard library at load time |
| `hints` | every parameter and return has a type hint; every function and method a docstring |

A budget is exact: above it is an error, and below it the doctor asks to lower it to the count, so a gain is kept. It
only goes down.

## 5. Pull request
1. Commit each step with `step_done` (the `work` skill).
2. Push the branch: `git push -u origin <branch>`. Git is free off a protected branch.
3. Open the pull request on the host (GitHub: the `gh` tool or the web; GitLab: `mr_open`): what changed under a
   `## What changed` heading, the tests, what was not tested. That description is the handover (plan 230):
   `lookback.built` tells it back; no handover file is edited.
4. `plan_write.merge(pr=n)` merges it once its `tests` check is green. main is protected: it changes only
   through a pull request with that check green, admins too. Never push to `main`, never force push.

## 6. Release
A session never runs the files it edits. It runs a release: a copy of `harness/` under `state/live/<sha>/`.
- A new session takes the newest main at its start, when the doctor is clean.
- A running session: `python3 <core>/anchor.py cli live update` brings merged main and puts it in force when its doctor
  is clean, with no form (the merge was the user's word). No restart. At a turn's start the harness does the same by
  itself, at most once in 10 minutes, when the home is on `main` and clean (plan 192): one note says so.
- The work tree's own code before a merge (a PC): `python3 <core>/anchor.py cli live publish`, the same form.
- `python3 <core>/anchor.py cli live status` says which release is in force.

| Changed | Runs after |
|---|---|
| gear, hooks, rules, skills, actions | the next call once the release is in force |
| `anchor.py`, `.claude/settings.json`, `.mcp.json` | a new session |
| the install | `python3 <core>/harness/entry/install.py` again |

The install: on a PC, Claude Code is started in the core repository and its own wiring switches the harness on. For
every session of a machine (the cloud), `install.py` writes the hooks into the user's settings, registers the MCP
server and allows the harness's own CLI (`--uninstall` takes it out). One core: an installed harness wins over a
repository's own copy; never two.
