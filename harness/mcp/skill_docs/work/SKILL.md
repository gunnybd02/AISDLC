---
name: work
description: Start here in every session - the whole workflow under the harness in one file, gather context, write and present a plan, the approval form, build each step, tests, verify, step_done, commit, push, merge request, close the plan.
core: true
---
# Work
Read this first in every session. The harness judges each tool call; work passes only through an approved plan. This
is the whole way, from the request to the closed plan.

## The tool
One tool: `mcp__harness__code`. It takes a script (`code`, `groups`), or `search`, `skill` or `block`. The skills write
their calls as `find`, `guide` and `run`; this is what each means with the one tool:

| In a skill | With the tool |
|---|---|
| `find(query)` | `code(search=query)`: the functions, then the skills that fit |
| `guide(name, "skills")` | `code(skill=name)`: the skill's text |
| `guide(name, "mcp")` | `code(block=name)`: the block's functions by group |
| `run(block, action, args)` | a script `from hx import <group>; print(<group>.<action>(**args))`, the group `<block>_write` for an action that changes something and `<block>_read` for the others, declared in `groups` |

The skill `code` shows how to write a script. `find`, `guide` and `run` are still answered, unlisted, for one release.

Four skills are core: `work`, `refused`, `store` and `harness-dev`. Claude Code lists them in every session (the
install and each session start copy them from the release into `~/.claude/skills`; a copy edited by hand is
written over). Load one with the Skill tool or `/work`; that counts as read, as `code(skill=name)` does. The other
skills (one kind of job each) are found with `code(search=...)` and read with `code(skill=name)`.

Without the MCP tool, the same from the shell (`<core>` is the path the session-start message names):
```
python3 <core>/anchor.py cli tool find <words>
python3 <core>/anchor.py cli tool guide <name> --mode skills
python3 <core>/anchor.py cli tool run <block> <action> '<args as JSON>'
```

## Always
- No edit before the user's "Approve" in the form. A typed "ok" approves nothing.
- Only the user answers a form: call AskUserQuestion with the questions alone, exactly as the harness gave them.
- Never `git commit` in the shell: `step_done` commits.
- Never open `.claude/state/`: read the ledger with `run("ledger", "db_query", {"sql": "SELECT ..."})`.
  The harness records every call, shell line, file write, skill load and the tokens of each turn by itself;
  you record nothing. `run("ledger", "chain_check")` says whether the evidence is whole.
- Say in a shell call's description, in plain words, what the command does and what it changes.
- A call was refused: read the reason, then `guide("refused", "skills")`. Never look for a way around a gate.
- The work is on the harness itself: `guide("harness-dev", "skills")`.
- `plan_present` and a child's `take` are refused until the skills of the work are read and, when the repository has a
  `CLAUDE.md` or `AGENTS.md` at its root, a Read of each, all in this epoch: one refusal names every unread one.

## 1. Gather context
Reading needs no plan. Read the code the request touches, its tests, and how the repository runs them (its CI, its
README). Ask the user what is unclear. Go on when you can name every file to change and the test of each behaviour.

With a context folder of repository maps (a path, or `HARNESS_CONTEXT`): `run("context", "now", {"path": "..."})`
first says where you stand and the next calls, and `run("context", "where", {"words": "..."})` finds a feature's files
and tests (`guide("context", "skills")`). Before a step's verify, `run("context", "impact", {})` names the tests the
change reaches, with the verify line that runs only those, and the rules (ac) of the features it touches; it needs no
map for the tests.

**Work in another repository** (a session the user guides starts on AISDLC, where its harness runs):
1. `add_repo {owner, repo, access: "push"}`: the harness asks the user first (`repo.attach`); only their Allow attaches it.
2. Run the clone command its answer gives (into `/home/user/<name>`), then `register_repo_root` as it says.
3. Read the clone's own `CLAUDE.md` and `AGENTS.md` when present; then plan with `repos` naming its URL: the plan's
   root is found by URL from either door.

## 2. Plan
1. Stand in the repository the work is in: the plan's root is the folder the call is made from, and every path of
   the plan is relative to it (no `..`, nothing in `.git`). You make no branch: when the form approves a plan on a
   protected branch (main) or a detached HEAD, the harness makes its branch `plan/p<N>-<6 hex of its desk id>` at
   HEAD, keeping any change not committed yet; step_done commits there and `git.push` pushes it (plan 192).
2. Pick the tier. Light, for a small change: `title`, `what`, `files`, and `tests` when there are any.
   ```json
   {"title": "Fix the date parser", "what": ["A date without a year reads as this year"],
    "repos": {"shop": {"url": "https://github.com/acme/shop", "base": "main", "verify": ["npm", "test"]}},
    "files": ["src/dates.py"], "tests": ["tests/test_dates.py"]}
   ```
   `repos` names the repository the plan works in, by URL, with its test command (`verify`, a list of words;
   `{python}` is this Python), its base, and optionally `path` (a folder) and `pipeline`. Form 1 shows it. The plan's
   folder must be a clone of one of its repos; that repo's `verify` is what verify runs. A plan with tests needs one;
   a plan with no tests (docs) needs none. `limits` may lower the orchestra limits, `banned` adds words commit text
   never holds.
   Full, for anything with steps: `steps`, and then `overview`, `code`, `services`, `checks`, `assumptions`,
   `notDoing` and `risks` are needed too.
   ```json
   {"title": "Add the export door",
    "overview": {"problem": ["..."], "need": ["..."], "how": ["..."], "accept": ["..."]},
    "services": ["agent-code"], "what": ["..."], "checks": ["..."], "assumptions": ["..."],
    "notDoing": ["..."], "risks": ["..."],
    "code": [{"file": "src/export.py", "code": "def export(rows): ...", "reason": "the one new function"}],
    "steps": [{"commit": "Add export", "points": ["write export()"], "files": ["src/export.py"],
               "tests": ["tests/test_export.py"],
               "behaviors": [{"id": "export.csv", "what": "rows become CSV lines", "how": "unit test",
                              "why": "the user reads them in a sheet", "test": "tests/test_export.py"}]}]}
   ```
   - `title`: one line, 3 to 80 characters, two words at least, no double quote.
   - Points (`what`, `checks`...): at most 10, each at most 200 characters. `overview`: all four keys, 5 points each
     at most.
   - A behaviour id looks like `a.b-c`; one in a step becomes `s<n>.<id>`. Each needs `what`, `how`, `why`.
   - `services`: `agent-code` (the work is in this root) or the declared units.
3. `run("plan", "plan_present", {"plan": {...}})`. Problems come back as a list: fix all of them, present again.
4. The answer ends with the form call. Write one line (the title and the revision), then call AskUserQuestion with
   exactly that question, header and options. Nothing after it.
5. "Approve" opens the plan. "Change plan": take the user's words,
   `run("plan", "plan_revise", {"plan": "<pd-id>", "changes": {...}})` with only the items that change, ask the new form.

`run("plan", "plan_show", {})` shows the plan as the user reads it; `run("plan", "plan_status", {})` its state;
`run("plan", "plan_drop", {})` stops one that still waits. A new plan approved while another is open closes the old
one as superseded: to change work in hand, revise.

**Parts as subagent lanes in this session** (`orchestra: {"mode": "own", "atOnce": N}`, plan 195): the skill
`lanes` (`guide("lanes", "skills")`). A lane that takes its card follows its brief, not this skill.

**Parts for child sessions**: the whole procedure is the skill `orchestrate` (`guide("orchestrate", "skills")`). In
short (`docs/05b-orchestra-cloud.md`): a full plan with `children`, each card
`{name, unit, goal, ac, read?, change, tests?, actions?}`; each AC names a visible case; a unit is `home`
or a repo the plan names in `repos` (any repository, or a folder of a shared one). One "Approve" approves them all.
You write no test: each child writes its own. `run("orchestra", "tickets", {})` opens each child's issue; per child,
`run("orchestra", "spawn", {"name"})` gives the brief and the `create_session` call; the hook records the child from
that call's answer, so you type no session id (`run("orchestra", "started", {"name", "sid"})` only for a session
opened by hand; 3 run at most; `run("orchestra", "status", {})`). A harness plan's test paths must each name a module
of their block (`utils/plan/testlayout.py`): plan_present refuses one that does not. While it
runs no other plan opens in the session; revise it instead. When a child says "handed back":
`run("orchestra", "check", {"name"})` (the project's CI not red, or no CI; then, on its pull request merged with the
newest main, every AC needs a green test the child named for it; each AC's tests are kept in your ledger and every
older test it changed is named), then `accept` (it merges the child into main itself) or `reject` with why (3
rounds). A card that names `acTests` (the old way: tests you wrote and locked) is refused since plan 140. A question:
`answer`. Both post a comment on its draft and give the signed order (fix or answer) for the child's running session: send it with `send_message` as given. When every child
is merged or forgotten: `run("orchestra", "close", {})` closes the plan once each child's ledger copy is in the store.
CI is the project's own: the harness never adds a CI file by itself (a plan may write one as normal work).

**A child session** (its first prompt is a brief: `You are child session ...`): nobody is at its keyboard.
`run("orchestra", "take", {})` first. When the brief names your draft pull request, take's first answer is only the
call that watches it (`subscribe_pr_activity`): make it, then run take again; the harness holds you until its hook
saw that watch, so the orchestrator's orders and your CI results wake you (plan 106). When the brief names an issue and a ticket file, take registers you before any
work: it gives two Drive calls (find the ticket file, download it once); the harness checks the file and the issue
against the brief and keeps no copy; run take again. Registered, the harness posts your registration as a comment on your issue (no file,
no commit); your card plan opens on your branch, cut from main by the orchestrator. Write your own tests: you may
write and commit any test file of your unit, new or older, with no door call (a file in a `tests`, `test` or
`__tests__` folder, or named `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`); register the test of each AC with
`cli add test <file> --behavior <the AC's id> --what "AC<n>: ..."` (the card plan names its first test for every AC).
A code file outside your card's change is refused. Every commit names #N by itself: it
starts `#N <name>: `. Your merge request goes into main; you never push to main or merge. The orchestrator's check
runs your AC tests on it merged with main, names every older test you changed, and merges it when each AC is green. "Registration failed": the reason is a question comment on your draft; stop at once. You talk by comments your
harness posts on your draft (question, handback); the orchestrator's are there too. Nothing goes under `.harness/`.
Then the loop of part 3, and
`run("orchestra", "push", {})` after every step. A question: `run("orchestra", "question", {"question"})`; it commits
your changed card files, and when nothing changes after it `step_done` adopts that commit (never `step_skip` it). Last:
`run("orchestra", "handback", {"changed", "checked", "notChecked", "risks", "testsChanged"})`. Both are pushed, and
the harness posts each as a comment on your draft pull request: that is how your words reach the orchestrator, whom
your push wakes. Never `send_message` (auto mode refuses it), then stop: you wait, and the harness
lets you change nothing until a signed order of the orchestrator arrives in your notifications (ReadNotifications).
A valid fix or answer opens one more round; stop: export and upload your ledger, then end. An order that does not
check out is ignored. Never AskUserQuestion, a plan of its own, a merge or a close.

## 3. Build each step
1. Edit only the files the plan names; any other file is refused.
2. Write the step's tests: each behaviour of the step needs its test file to exist.
3. Verify: `run("verify", "run", {"plan": "<pd-id>"})`, or `python3 <core>/anchor.py cli verify` (another command:
   add `-- <command>`; a longer run: `--timeout <seconds>`). It runs the tests in the plan's root and keeps a receipt
   of each file as the tests saw it. Through MCP the run is a process of its own (plan 253): a suite longer than
   15 seconds answers that it runs; call it again about a minute later, changing no file meanwhile, until it says
   passed or failed (a change starts it again). The CLI waits for the end.
   Run tests only this way, never `python3 -m unittest` or `npm test` by hand: the harness cannot read those, and
   outside auto mode each one asks the user.
4. Red: fix and verify again. A file changed after a green verify needs a new verify.
5. Green: `run("plan", "step_done", {"message": "<the commit message>"})`. The harness checks what the step owes and
   commits its changed files; the next step opens. Write the message as the author of the change: no AI co-author,
   footer or tool name, no robot emoji. Then it pushes the plan's branch to origin and the turn's end backs the
   ledger up at once (plan 226), so another session can take the plan over; a failed push is said, the step stays done.
6. A step that will not be done: `run("plan", "step_skip", {"why": "<one line>"})`, with changed plan files put back.
7. When an answer ends with a `Store:` line, or the end of a turn is held for the store (`store.unsaved`), the
   ledger's copy is due: `guide("store", "skills")`.

| `step_done` refuses | Move |
|---|---|
| `step-nothing-to-commit`: no plan file changed | do the work, or `step_skip` |
| `step-other-files`: a changed file belongs to another step | commit it in its own step |
| `step-owed`: a behaviour without its test, or no green verify of the current files | write the test, verify again |
| `step-protected-branch`: the branch is protected | work on a branch of the plan |
| a commit guard: a secret, an AI mark, a banned word, agent files | `guide("refused", "skills")` |

One more file or test with no new approval, from the shell:
```
python3 <core>/anchor.py cli add file <path> --behavior <id> --why "<why>"
python3 <core>/anchor.py cli add test <test file> --behavior <id> --what "<what it proves>"
python3 <core>/anchor.py cli add drop-file <path> --why "<why>"
python3 <core>/anchor.py cli behaviors add <id> --what "..." --how "..." --why "..." --test <file>
python3 <core>/anchor.py cli behaviors list
```
A wider change (a new step, another unit) is `plan_revise` and a new form. The turn does not end while a code file of
the plan changed since the last green verify.

Shell commands: write them plain (one command, plain paths), and edit files with the Edit and Write tools. A command
the harness cannot read whole (a script, a loop, `$VAR` paths, `git checkout <branch>`) asks the user, except in
auto mode: there it runs, and the harness compares the repositories before and after. A file it changed outside the
plan is named right after (`plan.outside_after`) and holds the turn (`stop.outside`) until it is undone or added; a
file it made (a `.pyc` of a test run) goes with `run("plan", "undo", {"files": [...]})`.

## 4. Ship
- Commit named files outside a step: `run("git", "commit", {"files": ["a.py"], "message": "..."})`. Paths from the
  plan's root, never `.` or a folder; the next `step_done` adopts the commit.
- Push: `run("git", "push", {})` pushes the plan's branch to origin, after the last step, from a unit's repository,
  on a branch that is not protected. The repository that holds the harness never pushes this way.
- Merge request: push first, then `run("git", "mr_open", {"title": "...", "description": "...", "target": "main"})`.
  The answer is a form with the full text; ask it exactly as given, and after the user's "Allow" call `mr_open`
  again with exactly the same text. No AI mark and no banned word in it. It goes through GitLab REST.
- Merge a GitHub pull request of the plan: `run("plan", "merge", {"pr": <its number>})`, once CI is green on it, or
  at once when the repository has no CI. The
  plan's one Approve covers this merge, as it covers each child's: no form is asked. The harness merges only the
  plan's own pull request: open, its head the plan's last commit, its base the plan's base, CI green on that commit.
  It merges at exactly that commit. CI red: refused with the failed checks (fix, push, merge again). CI running,
  not started yet (`waiting`) or unreadable: wait, then call it again. A plan with no children closes delivered with
  the merge, and the answer gives its plan-close copy; an orchestra parent's plan stays open for `orchestra close`.
  Any other merge (the merge tool, `merge_pull_request`) still asks the user's Allow.
- **The harness's own repository has CI** (`.github/workflows/harness.yml`): GitHub runs the whole suite and the
  doctor on every pull request and push to main, and main is protected: it changes only through a pull request whose
  check is green, admins too. So `plan.merge` waits for that check, as above. A repository with no CI: `plan.merge`
  merges when no CI ran (no run, no status, no workflow file), for every plan, and says so; each step's full verify is
  then the check.

The order of a plan: approved, steps (each verified green, then `step_done`), push, pull request, CI green (or no CI),
`plan.merge`, closed. All of it happens while the plan is open, so its ledger copies hold it all.

Git is free except where a protected branch is touched (`main`, `master`, the branches the repository protects on
GitHub, and the base of the plan in force). There
these ask the user first: `git add -A`/`.`, `--no-verify`, `reset --hard`, a force push, any write on the branch, a
push from the harness's repository, agent files (`.claude/`, `CLAUDE.md`, `.mcp.json`, `AGENTS.md`) staged or
pushed, git with `-c`/`--git-dir`/`--work-tree`. To run one:
`run("git", "run", {"repo": "<folder>", "args": ["push", "origin", "work"]})` (`args` are the words after `git`). Asked:
the answer is a form question; ask it exactly as given, then run exactly the same command again. Prefer a branch of
the plan and a merge request.

## The cost report
`run("report", "mr_cost", {"from": "2026-11-01", "to": "2026-11-26", "slug": "<artifact>"})` writes the MR cost page of a
UTC time range in one call, with no plan (guide `report` for all of it): one row per merged MR (read once from GitHub
and kept in the ledger), a row for the work tied to no plan, the mode of each row (single, parent or child, in the
user's Vietnamese headers), parent and child tokens by type, tool calls and USD at the harness list prices; a plan's
parent cost counts once, on its last MR. It writes `.harness-export/report/mr_cost.html` and its data `mr_cost.json` of
the working folder and answers the totals and the calls that publish it: with a slug, `get_artifact`, then
`publish_files` of `index.html` only (the slug is an argument, never kept in a file); with none, `publish_files` for a
new artifact. The page loads the artifact's own `assets/gate.js`, its password gate, which a republish keeps. From a
folder with no repository, name it: `{"repo": "owner/name"}` (else GitHub is not read).
A child's cost comes first from the platform's record of its whole session (plan 120), which the hook keeps from the
answer of `archive_session` or `get_session`: its USD on the page is the platform's own figure. For an archived child
with no record, call `get_session` with its session id once. Next comes the `Usage:` line of its last handback, which
stops at the handback; for an older child, give its copy's totals once with `{"copies": {"97/copyfill": {...}}}`
(plan and name: names repeat across plans). Prices are the published list prices (plan 120): a cache write of 1 hour
costs 2 times the input price, of 5 minutes 1.25 times, and a Haiku 5.5 message whose prompt is over 100K tokens is
priced on its long card.
A project report (history, tool calls, the store; plan 229) is the skill `fullreport` (`guide("fullreport", "skills")`):
`run("report", "load", {})` until every store copy is in the memory, then `run("report", "analyze", {})`; no script.

## Load an old session (resume, plans 212 and 214)
Only when the user asks to load, resume or continue an old session. When they name it (its app title, the name its row
has in the sessions index `sessions.csv`; a child is `<title>_child<k>`): `run("sessions", "resume", {"name":
"<its name>"})`, never the platform's session list and never a search of the whole store. Then make only the Drive
calls the harness names (plan 220): its answer names the first, and each next one comes with the Drive answer itself, as
a note after a search or in the download's own answer (the index search and download, that session's folder searched
newest first, the download of its newest copy; the hook reads the index and joins the copy). The copy's download
answers with the brief, down to its line `End of the brief`: one resume call and four Drive calls at most. Call resume
again only when no next call is named, or the brief's end line is missing. An unknown name answers the names the index
holds: ask the user which one, never guess. With no name, `run("sessions", "resume", {})` loads the newest other session
the same way (the store search, then the download of its newest copy). Its brief gives that session's standing rules,
its last turns typed by the user with your final replies, its open plan and crew, and the user's last request: follow
it, and do not ask the user to say it again. It is as new as that session's last backup: turns typed after it are not
in the store yet (the backup's pace, `guide("store", "skills")`).
`{"sid": "<session id>"}` reads a session the ledger or the memory holds; `{"sid", "turn": n}` gives one turn whole.
When the user gives a rule for all later work, keep it in their words: `run("sessions", "rule", {"text": "..."})`
(`{"drop": "<id>"}` ends one).
**Takeover** (plan 226): when the brief shows an open plan and the user asks to carry it on here,
`run("plan", "takeover", {"sid": "<its session id>"})` checks it and presents it under its own desk id; ask its form
exactly as given. The user's Approve moves the plan here (its number, branch and finished steps; the clone goes on its
branch at origin's head), and the answer gives the old session's `archive_session` call: make it. A refusal says why
(a plan in force here, a newer step on origin than the copy knows...). A plan with children or lanes is not taken
over yet.

## 5. Close
1. A plan in the harness's own repository stays open in Deliver after its last `step_done`: push its branch
   (`run("git", "run", {"repo", "args": ["push", "-u", "origin", "<branch>"]})`), open its pull request into the
   plan's base, wait for its green CI check, then `run("plan", "merge", {"pr"})`;
   that merge closes it delivered.
2. Any other plan: `run("plan", "plan_close", {"summary": "<what was done>"})`. The harness builds the account from
   the ledger and answers with the close form. Ask it exactly as given; only the user's answer closes the plan:
   "Delivered", "Drop plan" (abandoned), "Keep open" (it stays open).
3. Tell the user in one or two lines what was delivered and what was not.
4. Old plans still open: `run("ledger", "plans_settle", {})` lists them and what proves their end; with
   `{"write": true}` it ends the proven ones; `{"drop": ["<pd-id>"]}` ends unproven plans of sessions that no longer
   run, after the user's "Allow" in the form it gives.
