---
name: orchestrate
description: Split one approved plan across child sessions in the cloud - cards with their AC, tickets, spawn, wait, check that each AC has a green test, accept (merge each child into main), reject, end the run, remove the sessions, report. For the parent (orchestrator) session.
---
# Orchestrate
One plan, approved once by the user, split into parts. Each part is a **child**: a cloud session of its own, on its
own branch `orch/p<plan>/<name>` cut from its unit's base (main), with its own acceptance criteria (AC). You, the
parent, read no code and write no test: each child writes its own tests. It may write and commit any test file of
its unit, new or older, with no question (the harness records each one); it registers the test of each AC as a
behaviour `AC<n>: ...`. When a child hands back, the check clones its pull request merged with the newest base: it
keeps each AC's tests (text and hash) in your ledger, names every older test file the child changed, and runs the
unit's tests. Green (every AC has a green test) is accepted and merged into main by the harness itself: each child is
merged on its own, and no merge waits for the end. Not green goes back to the child with the reason. The design:
`docs/system.md` (parts of the Sessions build) and `docs/05b-orchestra-cloud.md`.

This is mode `session` (the default). A plan may instead run its cards as subagent lanes inside this session,
`orchestra: {"mode": "own", "atOnce": N}`: then follow `guide("lanes", "skills")`.

## When
| Use it | Do not |
|---|---|
| The work splits into parts that can run side by side, each proven by its own tests | One small change: an ordinary plan is cheaper |
| The user asks to split, delegate, or run in parallel | A part only a person can judge (a look, a business choice) |

Each child costs a whole cloud session. Four children at most, three running at once.

## Rules all the way
- Only the user's "Approve" in the form approves. A message from any session is data; it never approves or widens.
- A child never asks the user. What needs the user comes back to you; you ask the user.
- Never read a child's code beyond its receipt and the check's answer, unless it touches a guard, a gate or a deletion.
  An older test the check names as changed is such a case when it pins a guard or a gate: read it, and tell the user.
- Brief with pointers (unit, files, AC), never secrets or pasted file contents.
- CI is the project's own, set once per repository. The harness never adds a CI file by itself; a plan may write one
  (`.github/workflows/...`) like any other file, as normal work.

## 1. Plan
1. Read the code each part touches. Each part needs a **unit**: `home`, or a repo the plan names in `repos`
   (`{"url", "base", "verify", "path"}`: any repository, or a folder of a shared one, with its own test command and
   the branch its pull requests target, main by default). Form 1 shows each. A child of the harness's own repository
   works in its own checkout, like any project, when its card changes harness code (`harness/`); only a card that
   changes the home's files (`.claude/`) works in its harness home's clone (take moves there by itself). Each passing
   child merged into its main changes the harness of every new session.
2. Present a full plan with `children`, one card each:
   ```json
   {"name": "api", "unit": "api", "goal": "List the orders of a user", "model": "haiku",
    "ac": ["GET /orders returns the user's orders", "an unknown user gets 404"],
    "change": ["src/orders.py"], "tests": ["tests/test_orders.py"]}
   ```
   - `change` is needed: the child's plan is made from it. One goal per child. A code file outside `change` is
     refused to the child; a test file never is (a file in a `tests`, `test` or `__tests__` folder, or named
     `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`: `files.is_test`).
   - `tests` names the test files you expect; the child may write any other test of its unit too.
   - `features` (at most 8) names the features of the map the card works on (`module.feature`, or a short name;
     `run("context", "where", {"words"})` finds them). Spawn then puts each one's meaning (does, why, ac) and code
     layer (files, importers, the tests a change reaches) in the child's brief, from the context folder (spawn's
     `path`, else `HARNESS_CONTEXT`) and your clone of the unit, so the child starts without searching; the brief tells
     it to run `context impact` and those tests before its handback. A name the map lacks, or no map, is said.
   - `model` is the child's model type: `sonnet` (the default when not named), `haiku`, `opus` or `fable`. Form 1
     shows it on every child line (`model: haiku`), so the user's Approve is the consent for it: the child opens on
     it with no second form. Another type is refused with the list. Pick the cheapest model that can do the card.
   - `gate: true` on a card that touches a gate (a hook, a net, the shell or write guards, the orchestra's check or
     accept, the order key, a price; plan 133): form 1 says it on the child's line, and the shell autopilot checks
     that child but never accepts it; you read its code, then accept. Any value but true or false is refused.
   - What a card's `change` may name (plan 157): harness code (`harness/...`) and any project file freely; under
     `.claude/` only `.claude/docs/`, and then the card must be `gate: true`, so you read it before you accept.
     Any other `.claude/` path, and `CLAUDE.md`, `CLAUDE.local.md`, `.mcp.json`, `AGENTS.md` and `anchor.py`, stay the
     user's word: `plan_present` refuses them with why. `read` and `tests` paths are not narrowed.
   - Write no tests yourself: the child writes them (the user's choice, 2026-11-24). A card that names `acTests` (the
     old way: tests you wrote and locked) is refused since plan 140. With a test command per file, write `{test}` in
     the repo's `verify` (`["{python}", "{test}"]`): the check then runs each AC's tests alone.
   - Each AC names a visible case (an input and its result); "it works" is refused. The check judges an AC only by a
     green test the child named for it, so make each AC exact enough that its test cannot miss the point.
   - The plan's own files are what you commit yourself at the end (a note, a doc); name them from the start.
3. Ask the form. One "Approve" approves every child, its model and the merge of each passing child into main. While
   it runs, no other plan opens in this session. From here the harness drives (the autopilot): you make the tool calls
   its answers give, answer questions, and tell the user what only the user can decide.

## 2. Open the tickets, then start the children
You write no test. The next call is `run("orchestra", "tickets", {})`: a child with an issue is registered by it.
The harness opens one
GitHub issue per child, in one format, harness-issue/1: the title `[p<plan>] <name>: <goal>`, the sections Goal,
Acceptance criteria, Scope, Tests, Locked acceptance tests, Branch and Commits, and a machine block with its hash. Never edit an
issue by hand: the child's take refuses it. Every commit on a child's branch starts `#N <name>: ` (the harness writes
it). It also writes the ticket file, a CSV row per child, into `.harness-export/`. Make the Drive calls its answer
gives: the folders `<project>/P<plan>-<title>/<child>/` (found or made), then `ticket.csv` into the child's folder; the
harness reads Drive's answers and records them (the ticket by the hash of its content). Spawn waits for the child's
issue and, with a store folder, for the uploaded ticket file; the brief then names both.

Tickets also opens **your control pull request**, once: the branch `plan/p<plan>` from the base with one empty start
commit, and a draft pull request into the base (kept in your ticket as `control`). Tickets' answer begins with the
watch call of your control pull request, `mcp__claude-code-remote__subscribe_pr_activity {owner, repo, pullNumber}`:
make it first. It is the one pull request you watch: a pull request's events go to one session, and each child
watches its own draft. Your own files go on that branch at the end, so it becomes your pull request, merged by
`run("plan", "merge", {"pr"})`.

For each card: `run("orchestra", "spawn", {"name"})` gives a short `create_session` call: the title and a fill tag
(`harness-fill:<12 hex>`). The harness keeps the whole call (the brief, the model type its card names (sonnet when
none), the tags and the source) and the hook puts it in place of the tag when the call runs, so you never copy the
brief; send the short call exactly. The plan's Approve consented to the model: spawn keeps a one-use pass for exactly
that call, so it runs with no form. A tag is filled once (`fill.unknown` refuses it again: spawn again for a fresh one).
Spawn first cuts the child's branch from the unit's base with one start commit (`#N <name>: start`, which changes no
file), and opens its draft pull request into the base, once.
You do not watch it: the child's take answers the watch call of its own draft, alone, and holds the child until its
hook saw that watch, so the reviews on it wake the child. The brief names your control pull request, and the child's
record keeps it, so its question and handback post their review there (plan 106). Make the `create_session` call and wait for its answer: the hook records the child as running with the session id that answer gives, and the card's
model (`crew.autostart`, only for a call filled from a spawn's kept call). You type no session id and make no
`started` call; `run("orchestra", "started", {"name", "sid"})` is the fallback for a session opened by hand (the same
id says it is recorded already; another id is refused). After the first child, set the one check-in the hook's note
gives (a child that dies silently wakes nobody).
Accept later makes that draft ready and merges it.

## 3. Wait for the doorbell
Do not poll. A child cannot message you (auto mode refuses it). It pushes, and its harness posts its question or its
handback as a comment on its draft pull request, then one short review on your control pull request
(`<kind> of <name> at <sha12>`): that review wakes you at once (a review wakes a watching session; a plain comment does
not). While a handback waits for CI, the doorbell gives a 3-minute check-in (its CI result wakes the child, not you).
A child with no CI and no handback yet gets no check-in: its handback's review wakes you (plan 108).
Then ring the doorbell: the harness reads each child's pull request on GitHub itself (every check run
and status of the project's CI, new comments, the head), records them, and names the next step. A check runs the
child's tests, past the MCP door's 60 seconds, so through MCP (`run("orchestra", "doorbell", {})`) it only reads and
names its shell command (plan 119); that command, `python3 <core>/anchor.py cli tool run orchestra doorbell
'{"shell": true}'`, also checks and accepts. Since plan 120 the wake-up line and the check-ins name it themselves:

| The doorbell says | Do |
|---|---|
| wait (CI runs, CI red while it works, no handback yet) | nothing; a review on your control pull request, or the check-in, wakes you |
| CI has not started on `<sha>`: wait (a workflow file, no run yet: `waiting`, never read as no CI) | set the 3-minute check-in it gives |
| CI is RED after its handback, the failed checks named | `reject` with those checks |
| it asked a question | `answer` (its comment holds the question) |
| it handed back and CI is green, or there is no CI | `check`, then `accept` |

**The autopilot** (`utils/orchestra/autopilot.py`) takes the `reject`, `check` and `accept` steps itself in the same
call: a green check is accepted (merged), a check that is not green is sent back with the check's own lines, red CI is
sent back with the failed checks. Its lines start `Autopilot:`. The harness posts each order (fix, answer, stop)
itself, as a review on the child's draft (`orders.give`): the child watches its draft, so the review wakes it, and its
harness checks the order's mac, round and your session named in it. Since plan 136 a child holds no key that signs:
its brief holds only the end of a one-way sha256 chain (`anchor`, and `from`, the last round sent before it); each
order carries its round's link (` | key <64 hex>`) and is signed with it (`utils/orchestra/chain.py`, 64 rounds), so
a child can check an order but cannot make the next one. A child spawned before keeps its key. You send nothing. Only when that post fails (or
with an older child that does not watch its draft) the answer gives the `send_message` call to make instead. A
question stays yours to `answer`. A check that cannot go yet, or a send-back the rounds refuse, is said: ring again
soon, or ask the user. A child whose card touches a gate (the shell guard, the order key, a hook, a price): ring through
MCP (it only reads), run its `check` alone, read its changed code, then `accept` or `reject`: the autopilot would merge
a green check unread (plans 116 and 119 sent such children back for holes their tests did not show). A card with
`gate: true` (plan 133) is safe from that: the shell autopilot checks it and stops with "touches a gate: read its code,
then accept"; a red check is still sent back.

**A revision reaches started children** (plan 116, from the release after it). After the user approves a revision
that changes a started child's card, run `run("orchestra", "tickets", {})`: it updates that child's issue and ticket
row. Then an answer or fix order to the running child carries the new card, signed with the order, and the child's
harness opens its card plan again for it; a child spawned again registers against the updated issue. An order is
checked by its mac and its round. Since plan 119 its words travel encoded in its signed line (any character is safe)
and a child takes any round above the last one it took, so a refused or skipped order no longer blocks the next; an
old or repeated round is still refused. A child started on an older release still wants the very next round and its
words plain: write those with no angle brackets or braces (plan 116: such an order failed its mac).
Plan 136 found two bugs that kept a revision from a started child; plan 138 fixed both. `cardsync.changed` no
longer leaves out a child marked `fresh` (reject and answer mark it before the order is made), so the order carries
the card (seen live in plan 138). After a revision, tickets uploads the ticket files into the plan's number folder
(`P<number>-...`, `tickets.numbered`), where a child spawned again looks; its take searches the newest `ticket.csv`
(`orderBy: modifiedTime desc`, an argument of `search_files`), and a download that is not its brief's is only named
in "Register first" (a soft note: it never refuses). Only the uploads made before that merge went to `P<id>-...`.
**A question keeps the child's work** (plan 116): a child's question commits its changed card files and its test
files in its signal commit, so a new session of the child continues from its branch; any other changed file is named.
When nothing changes after it, the child's bare `step_done` adopts that commit once a green verify saw its files
(plan 203), so the step is done with its ACs active; `step_skip` would leave them skipped and the check uncovered.

A repository with no CI skips the CI phase: each step's full verify in the session is then the check, and the check
reruns each AC's tests. The harness's own repository has CI: a child's pull request waits for its green run. When only the user can decide, ask the user
first.
`run("orchestra", "digest", {})` shows every child in one line.

## 4. Check, then accept or send back
The doorbell runs these by itself; call them by hand only when it says so or the user asks.
1. `run("orchestra", "check", {"name"})` keeps the comments it reads, once, as the doorbell does (`talk.heard`, plan
   133): the handback's comment and its `handed back` story row, at the comment's GitHub time. The head of the pull
   request must be its handback's commit; the project's CI
   on it must not be red (red: send it back) and must have finished (running, or `waiting`: a workflow file at the
   commit and no run yet, wait); no CI (no run, no status, no workflow file): skipped. The child makes
   its draft ready at its handback, before it pushes, so a CI that skips drafts runs on the handback commit; a draft
   that still shows no CI is made ready once here (the fallback), so a CI that skips drafts runs. Then it clones the branch merged with the
   newest base (a conflict names the files: send it back). Then (`utils/orchestra/proof.py`): each AC needs an
   active behaviour `AC<n>: ...` that names its test; the text and hash of each AC's tests, as the branch holds them,
   are kept in your ledger (`pl_notes` of kind `proof.test`, the ticket's `proof`); every older test file the child
   changed is named; the unit's command runs (a `{test}` command runs each AC's tests apart, and the older changed
   tests too). Green only when every AC has a green test; an AC with none is named. **The card is the limit**
   (plan 120): every file the branch's own commits added, changed or deleted since its fork from the newest base is
   compared with the card: a file outside its `change` list that is not a test file of its unit is named
   `outside its card: <path>` and the check is red. Its code is judged against the card the user approved, not
   against an order (a child spawned before plan 136 holds the key that signs its orders). A child whose card misses
   a file asks a question; a revision then adds the file. **What the change reaches**: the files the branch's own
   commits added or changed give the tests they reach (imports, test names, the fast map:
   `utils/context/layers.check_impact`); those run with the AC tests, and a red one makes the check red. The last
   lines name them and the features the change touched with their ac, from the context folder (check's `path`, else
   `HARNESS_CONTEXT`; the autopilot uses the setting): read those rules before you accept.
2. Not green: `run("orchestra", "reject", {"name", "why"})` with the check's words. It posts the words as a comment on
   the child's draft and posts the signed order (fix, its round) as a review there; only when that post fails does the
   answer give the `send_message` call to make. Only if the child's session ended, spawn opens a fresh one. `answer` works the same. Three rounds at
   most; the fourth is the user's call (`forget`, or what the user says).
3. Green: `run("orchestra", "accept", {"name"})` merges the child into main itself: the draft made ready, then merged
   at exactly the commit the check tested (a head that moved since, or a pull request into another base, is refused:
   check again, and no stop order goes). The user's approval of the plan covers this merge; it runs in harness code,
   and the merge gate still asks the user for any other merge. Once those checks pass it posts the signed stop order as
   a review on the child's draft **before it merges** (plan 108): the merge closes the draft, and GitHub then ends the
   child's watch, so a stop posted after the merge never arrived (plan 107). The child uploads its ledger copy and
   ends; a failed post gives the `send_message` call instead, and the merge goes on; a merge GitHub refuses after the
   stop says the child was told to stop. Its answer gives the `archive_session` call. GitHub's automatic delete of head branches (the
   user turns it on once in the repository's settings) removes the child's branch. After the merge it closes the
   child's issue as completed (plan 179); a refusal is one line of its answer. **The map follows the merge**: with a
   context folder that maps the unit's repository (accept's `path`, else `HARNESS_CONTEXT`; the autopilot uses the
   setting), accept then syncs the map at the merge commit and drafts the child's ACs as
   `<ac> [from p<plan>.<name>.ac<n>]` into the features its tests import, with a `checkpoints.csv` row. A sync error is
   one line after the merge; the merge stands. Read the drafts with `context feature`, and put a misplaced one right
   with `context note` (guide `context`).
   Your own docs that name a child's new calls cannot pass on your control branch (it stays on the old base, and a
   merge of the base is refused): give such docs to a gate child, or write them in a small plan after the close.
4. A child that will not come back: `run("orchestra", "forget", {"name", "why"})`: it closes nothing at once (it may
   be spawned again on its issue and draft); the plan's close closes them as not planned. It posts the child's signed
   stop order as a review on its draft, as accept does (plan 185; a failed post gives the `send_message` call): the
   child uploads its stop copy and ends, and the close waits for that copy. A session the user wants back: `run("orchestra", "release", {"name", "why"})`: its issue and draft are the user's.
   `run("orchestra", "read", {"name"})` shows a receipt.

## 5. Close
The hook closes the plan by itself when it sees the last child's copy in a Drive answer and every child is merged or
forgotten: its note starts `Autopilot: Plan ... is delivered` and gives your plan-close copy's upload call and each
archive call. Else, when every child is merged or forgotten: `run("orchestra", "close", {})`. When no child was
merged and no step of your own was done, close says the plan `is closed with nothing delivered` and keeps it as
abandoned (plan 171): tell the user so; then it also closes the control pull request (plan 179).
After a stop order the close waits for the child's stop copy (`child-stop-...`): "its stop copy is not in the store
yet" means search again a little later; ten minutes after the stop its handback copy is enough (plan 179).
Old harness issues and drafts of plans before plan 179: `run("orchestra", "tidy", {"repos": ["owner/name"]})` from the
shell door (many GitHub reads); it answers one form of groups; ask it exactly as given, then tidy again, once: it
closes exactly the ticked groups. A plan open here and a draft touched in the last day are left alone.
- Your own files: on your control branch `plan/p<plan>` (fetch it, then `switch -c plan/p<plan> FETCH_HEAD`), commit
  them as the branch is, with no merge of the base (the commit gate refuses `git merge`): a bare `step_done` commits
  there, its empty start commit on the plan's base counting as where the branch may stand (plan 109; before it,
  `run("git", "commit", {files, message})` came first and `step_done` adopted the commit). Push it, and once CI is
  green on your control pull request, or at once with no CI, merge it with `run("plan", "merge", {"pr"})` (no form:
  the plan's Approve covers it; it waits a few seconds for GitHub to show the pushed head before it refuses). The plan stays open after that merge;
  then close again. (A plan opened before the control pull request uses a branch of its own and opens its pull
  request.) Merge it last, once every child is merged or forgotten: each handback review lands on it and wakes you only
  while it is open, so `plan.merge` refuses it before (`merge-children-running`, plan 191).
- **The children's databases.** With a store folder set (`HARNESS_DRIVE_FOLDER`), the plan is done only when every
  child that ended has its database in the store. Each child uploads its own at handback, as `child-...db.xz` (`.db.gz` before plan 134) in its
  own folder `<project>/P<plan>-<title>/<child>/` (beside its `ticket.csv`). When close says "Not synced yet": search
  the store folder with the Drive tool
  as it says; the harness reads Drive's answer itself; close again. A child with no copy: wait a little and search
  again. Only for a child whose session can never upload, ask the user the "Close plan ... without the database"
  form.
- Then the plan is delivered: make the archive calls it gives, delete the check-in, and upload your plan-close copy
  (the harness made it in your working folder; the answer gives the exact call).
- **A child's cost** (plan 120): the answer of `archive_session` (or of `get_session`) is the platform's record of the
  child's whole session; the hook keeps its tokens by type and its cost in your ledger, a newer record over an older
  one. `report.mr_cost` takes it before the `Usage:` line of the child's handback, which stops at the handback.

## 6. Remove the sessions, then report
Accept gave each merged child's archive call. For a forgotten or released child:
1. `run("orchestra", "remove", {})` gives one checklist. Ask it exactly as given; the user ticks. A question of one
   child also offers "Keep all" (a question needs two choices); it archives nothing, and remove asks again later.
2. `run("orchestra", "remove", {})` again: it removes exactly the ticked children whose databases are in the store
   and gives each `archive_session` call. Make them. A ticked child not in the store yet waits (search, then remove
   again).
3. Report to the user: each child, its pull request, what was checked, what was sent back and why, what was not
   checked (from the receipts), and any branch GitHub kept.

| Refused | Move |
|---|---|
| `acTests ... is the old way and is refused` (plan_present, plan 140) | drop `acTests`: the child writes its tests, one per AC |
| `has no issue yet` (spawn) | `run("orchestra", "tickets", {})` |
| `is not in the store yet` (spawn) | make the Drive upload the tickets answer gave |
| `is watched by another session or agent` (watch) | stop that watch, then watch it here again |
| `runs on <type>, the model type its card names` (spawn, started) | give no model; to change it, revise the card's `model` |
| check: `asked a question` whose text starts `Registration failed` | the child's issue or ticket row did not match its brief; it did no work: read the reason; fix the plan (revise), or `forget` the child |
| check: `the project CI is red` | `reject` with the failed checks |
| check: `the project CI has not finished`, or `it is ready now` | wait for its result, then check again |
| check: `does not merge with the newest` base | `reject` naming the conflicted files |
| `has not passed a check this round` (accept) | check it first |
| `moved since the check` (accept) | check it again |
| `posted no handback` / `not handed back since it was sent back` | wait for its handback comment, or reject it |
| `neither merged nor forgotten` (close) | check and accept, or forget, each child still running |
| `the user decides now` | ask the user |
| `3 children run already` | wait: accept or forget one first |
| `merge-children-running` (plan.merge) | your own files may wait committed; merge once every child is merged or forgotten |
