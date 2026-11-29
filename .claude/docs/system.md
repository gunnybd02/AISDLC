# The system: the target design

Agreed with the user on 2026-11-18. This is where the harness is going, not what is built today (that is
`handover.md`). Each later plan says which part of this it builds. It replaces `units` in `project.json` (PRs 31, 53)
and the note files of `05b-orchestra-cloud.md` section 2b as the way parent and child work together.

**In one sentence:** the user approves *what* once, children build *how* freely in any repository given by URL, the
repository's own CI and the harness check everything, and the user allows the result once.

## 1. Principles

1. **Only the user's forms approve.** Form 1 approves the plan and each merge of a child that passes its tests.
2. **The repository describes itself.** Protected branches, CI pipeline, required checks and issues live in it.
3. **The plan carries the rest.** Repository URL, folders, tests, children, limits: all shown in form 1.
4. **The model calls, the harness decides.** No check rests on the model's word.
5. **Sessions never message upward.** A child talks through git and CI; the parent sends signed orders down.
6. **Everything is recorded by itself**, in each session's ledger; every ledger goes to one memory on Drive.

## 2. Who owns what (no project.json)

`project.json` and its reader `config.py` are removed.

| Owner | Holds |
|---|---|
| The repository | protected branches, CI pipeline, required checks, issues |
| The plan (form 1) | repository URL, base, folders (scope), test command, children, criteria, acceptance tests, limits (lower only) |
| The harness | the floor pipeline (base rules, banned words), the flow, defaults (3 children, 3 rounds), the forms |
| Drive | `<project>/P<plan>-<title>/` (the parent's final ledger) and `<child>/` in it (the child's ticket CSV and final ledger); `db/` (the safety copies made along the way) |
| The machine's environment | the Drive folder id; on a PC, the path of the user's ledger |

| Was in project.json | Now |
|---|---|
| `name` | dropped |
| `verify` | the plan (local tests); the repository's CI is the gate |
| `protected` | read live from the forge; `main` and `master` always count |
| `banned` | a row of the floor pipeline; a plan may add more |
| `limits` | defaults in the harness; a plan may lower them, never raise them |
| `units` | the plan: repository URL, folder, base |
| `ledger` | an environment variable on the PC |

## 3. The four parts

| Part | Job |
|---|---|
| Sessions | start a child, send it a signed order, stop it, archive it; hosts: cloud and PC |
| Plan | parent: one delegated plan, form 1 to close; child: its own plan, approved inside its scope by the grant |
| DB | each session's ledger records itself; copies go to Drive `db/` and are joined into one memory by row id |
| MCP server | `find`, `guide`, `run`; plug-ins: the forge (GitHub, GitLab) and the tracker (issues, Jira) |

## 4. What a repository needs (the ready check, at plan time)

`plan_present` answers one ready line per repository the plan names: what the forge says (reachable, the base exists,
issues on, the base protected) and the clone this session found. The line is a report, never a gate (PR 61, plan 160).

| Needed | When missing |
|---|---|
| the session can reach it (the user's account has access; public or private both work) | `add_repo`, approved by the user |
| a clone of it in this session (the current folder, the home's clone, or a folder directly in the current folder) | `plan_present` refuses and names `add_repo`, the clone and a new present (plan 160) |
| its own `CLAUDE.md` and `AGENTS.md`, when present, read in this context | `plan_present` and a child's `take` refuse and name a Read of each (plan 162) |
| issues are on, for a plan with children (one issue per child) | the user turns them on |

The repository's CI is its own: the harness adds no CI file and asks for no required check (since PR 103);
`plan.merge` merges on green CI, or at once when the repository has none. Once per repository; then any plan needs
only its URL.

## 5. The flow

```text
User              Parent              Drive             Repo+CI             Child
  |                  |                  |                  |                  |
== 1. Approve once =================================================================
  |                  | ready check      |                  |                  |
  |                  |------------------------------------>|                  |
  | form 1: repo, kids                  |                  |                  |
  |<-----------------|                  |                  |                  |
  | Approve          |                  |                  |                  |
  |----------------->|                  |                  |                  |
== 2. Set up =======================================================================
  |                  | tickets/ CSV     |                  |                  |
  |                  |----------------->|                  |                  |
  |                  | issues, AC tests (ledger)           |                  |
  |                  |------------------------------------>|                  |
  |                  | draft PR, watch  |                  |                  |
  |                  |------------------------------------>|                  |
  |                  | new session: #N  |                  |                  |
  |                  |.......................................................>|
== 3. Child works freely ===========================================================
  |                  |                  |                  | read issue #N    |
  |                  |                  |                  |<-----------------|
  |                  |                  | read ticket row  |                  |
  |                  |                  |<------------------------------------|
  |                  |                  |                  |                  | (harness: match?)
  |                  |                  |                  |                  | (own plan, in scope)
  |                  |                  |                  | commit #N, push  |
  |                  |                  |                  |<-----------------|
  |                  | CI event (doorbell)                 |                  |
  |                  |<....................................|                  |
== 4. Check ========================================================================
  |                  | (run AC tests)   |                  |                  |
==    red ==========================================================================
  |                  | order: fix (signed)                 |                  |
  |                  |------------------------------------------------------->|
  |                  |                  |                  | fix, push        |
  |                  |                  |                  |<-----------------|
==    green ========================================================================
  |                  | merge into main                     |                  |
  |                  |------------------------------------>|                  |
  |                  | order: stop (signed)                |                  |
  |                  |------------------------------------------------------->|
  |                  |                  | db/ ledger copy  |                  |
  |                  |                  |<------------------------------------|
  |                  | archive          |                  |                  |
  |                  |.......................................................>|
== 5. End: close ===================================================================
  |                  | db/ own copy     |                  |                  |
  |                  |----------------->|                  |                  |
```

`--->` a call or a write; `...>` a session started, archived, or a form shown; `(text)` work inside one session.

## 6. The pieces of work

**Form 1** shows: the repository URL and base; the ready check; the test command and limits; per
child its model, criteria, the paths it reads, changes and tests, and whether it touches a gate.

**The tests** are the child's own: it writes them and registers a test for each AC (a behaviour whose description
starts `AC<n>:`); it may write and change any test file of its unit. The check keeps each AC's tests (text and hash) in the
parent's ledger, names every older test file the child changed, and runs them again on the branch merged with the
newest base (`utils/orchestra/proof.py`). A card that names `acTests` (the old locked-test way, removed in plans 140
to 147, `locked-tests-removal.md`) is refused.

**Issue #N**, opened by the parent's harness in one format, `harness-issue/1` (`utils/orchestra/issues.py`):

| Part | Holds |
|---|---|
| title | `[p<plan>] <name>: <goal>` |
| sections, in order | Goal, Acceptance criteria, Scope, Tests, Locked acceptance tests, Branch, Commits |
| machine block | `{format, plan, planSha, child, repo, path, branch, start, scope, tests, acTests}` and its sha256 |

The section "Locked acceptance tests" and the field `acTests` stay in the format and are empty: an old issue that
holds them is still read.

**The registration** (format `harness-register/1`): the issue, its block's hash, the ticket file's hash and the plan's
hash. The child's harness posts it at `take`, after the issue and the ticket row match, as one comment on the issue
(`register.on_issue`; the oldest one counts). The ledger keeps it as a row; the card plan's approval names it.

**The draft pull request** (`utils/orchestra/draft.py`): at spawn the parent's harness cuts every child's branch from
the unit's base (main) with one empty start commit (`#N <name>: start`; GitHub opens no pull request without a
commit), and opens one draft pull request into main. The parent watches it (`subscribe_pr_activity`); `started` waits for the watch. Accept makes it
ready and merges it at the tested commit (`land.accept`); GitHub's automatic delete of head branches removes it.

**The commit format**: every commit on a child's branch starts `#N <name>: `, written by the harness (the parent's
start, steps, and the empty signal commits of questions and handbacks).

**The ticket CSV**, one per child, `<project>/P<plan>-<title>/<child>/<plan>__<child>__<sha>.csv` on Drive, its one
row written by the harness at form 1 (the model only uploads it by reference):

| key | plan sha | child | repo | issue | issue sha | branch | scope | AC tests | approved at |
|---|---|---|---|---|---|---|---|---|---|
| `41_issue_api` | `0ada55...` | api | github.com/acme/shop | #41 | `9f2c...` | `orch/p7/api` | `api/src/orders/;api/src/routes/` | | 2026-11-18T... |

The row's plan sha is the one its issue's block names (plan 147), so a revision that keeps a card keeps the row and
the issue in step. The column AC tests stays and is empty.

**The child's own plan**: its exact files, steps and tests; every commit names #N; approved by the parent's grant
only inside the scope.

**CI** is the project's own, set once per repository; a plan may write CI files as normal work, and the harness
never adds one by itself. The parent reads every check run and status of the PR head (`doorbell.ci_state`): red sends
the child back, running waits, none (no CI) skips the phase.

## 7. The gates (one rule set, three runners)

| Gate | Where | Checks |
|---|---|---|
| Child's harness | the child's machine | issue, ticket row and hashes match before any work; files only in scope; commits name #N; no secret or AI mark |
| CI (the repository's own pipeline, when it has one) | the forge, out of the child's reach | the project's rules and tests |
| Parent | the parent's machine | each AC's tests and the older tests the child changed, run again on the PR merged with main; a code file outside the card is red; the parent reads a gate card's code before it accepts |

The harness rules have one owner: the rows of the floor pipeline, run live in the child's harness.

## 8. How sessions talk

| Direction | How |
|---|---|
| Child to parent | a push; CI runs; the CI result wakes the parent that watches the draft PR. The hook names `orchestra.doorbell`, which reads GitHub itself: every check run and status, new comments, the head (`utils/orchestra/doorbell.py`) |
| Child's words | its registration (on its issue), question and handback, posted by its harness as comments with a `<!-- harness-comment -->` marker (`utils/orchestra/talk.py`); an empty signal commit wakes the parent through CI; never `send_message`, which auto mode refuses |
| Parent to child | a signed order by `send_message`: `fix`, `answer` or `stop` (`utils/orchestra/orders.py`); its words are also a comment on the draft, given to a fresh session in its brief when the child's session ended; nothing under `.harness/` is committed on any branch |
| Record | each CI result (`ci.result`) and each comment (`child.comment`: from the child, the orchestrator or a GitHub login) is one ledger row |
| Safety net | one timer check-in (about 50 minutes, then about every 4 hours), for a child that dies silently |

**An order:** `orch <plan> | child <name> | issue #N <sha12> | round <n> | kind <k> | mac <hmac>`, its body up to
`end of order`. The mac is HMAC-SHA256 with a key per child, made at spawn and carried in its card block with the
parent's cloud id and the rounds. The child's hook checks it where it arrives (a ReadNotifications answer or a prompt):
the parent's cloud id in the same text, plan, child and issue match, the round is the next one, the mac is right; it
records `order.received`. A valid fix or answer opens one more round of the card plan; stop: export, upload, end. An
invalid one unlocks nothing. After a handback or a question a child changes nothing until a valid order
(`child.waiting`); after stop only its export and upload pass (`child.stopped`). No order widens the scope or
approves anything.

## 9. Memory

- Each session's ledger records by itself: prompts, turns with their plan, calls, gates, commits, verify receipts,
  the issue a child registered, orders, CI events.
- Drive keeps one folder per project, plan and child (`utils/ledger/layout.py`):

  ```
  store/<project>/P<plan>-<title>/            the parent's final copy (plan-close)
  store/<project>/P<plan>-<title>/<child>/    the child's ticket CSV and its final copy (stop)
  store/db/                                   every other copy: turn ends, handbacks, pushes (the safety net)
  ```

  `ledger join` merges copies into one memory beside the ledger, each row once (`utils/ledger/join.py`), read by
  `db_query` with `memory: true`.
- The trace: form 1, ticket row, issue #N, branch, commits "#N", CI runs, parent's check, merge, close; a ledger row
  at every step.

## 10. Forms the user answers

| Form | When |
|---|---|
| Form 1: approve the plan | start |
| Only when needed | a 4th send-back round; `add_repo`; turning on a repository setting |

## 11. The harness repository is one repository

The same model applies. Its one difference: a merge into its `main` goes live in every session (publish on merge,
with the fallback, PR 57). The parent's own tests and the merge gate guard that.

## 12. Live facts this rests on

Probe of 2026-11-18 (draft PR 59, child session `session_01EXL6xZRuaNnqoVipxBhukR`):

| Question | Answer |
|---|---|
| Can a session push a CI workflow file? | yes |
| Does a CI result wake the session that watches the PR? | yes, within seconds |
| Does a child's PR comment wake it? | no: three comments, no event |
| Can a parent message a child it started? | yes, in about 2 seconds; the child acted on it |
| How does the message arrive? | through notifications, inside a tool answer, not as a prompt, even when the child was idle |
| What is `from-session`? | the parent's cloud session id (`session_...`), not its harness id |
| Can a child read Drive and comment on a PR? | yes, both |

Earlier (2026-11-17): a cloud child cannot message its parent (`05b-orchestra-cloud.md` section 2b).

Probes of 2026-11-19 (children A, B, C, each asked to `send_message` its parent once, in auto mode):

| Probe | Child set up with | Result |
|---|---|---|
| A | defaults, as `spawn` makes it | refused by Claude Code's auto mode check: `[Unsanctioned Communication]` |
| B | `send_message` in `extra_allowed_tools` of `create_session` | refused the same way |
| C | the repo's `.claude/settings.json` with `permissions.allow` for `send_message` (a probe branch, never merged) | refused the same way |

The harness had no part in any refusal. So a child speaks through comments on its draft PR and pushes.

Live run p17 (2026-11-19, issue 71, draft PR 72): lock with the CI workflow, the issue, the ticket CSV in Drive
`tickets/`, the draft PR and its watch, the first Actions run (`harness ci` WAITING, tests red before any code) and
the doorbell ("wait") all worked for real. The child stopped at registration: Drive's `download_file_content` answer
held no content ("(file sent separately)") and said "saved to <path>" of a `tool-results` folder. The hook now reads
that file, checks it and deletes it (PR 73).

Live run p19 (2026-11-19, issue 74, draft PR 75): the child registered (all 9 rules PASS in Actions), wrote the code
and handed back by a comment; CI and the check were green. Accept stopped: the cloud proxy refuses GraphQL (403), so
the draft was not made ready. PR 76 fixes it and the four other findings: `ready` falls back to the proxy's
`pulls/<n>/ccr/ready_for_review`; lock deletes the parent's untracked test copies; the brief names the parent's cloud
id; the doorbell line follows `ReadNotifications`; CI runs the tests only once the branch has code.

## 13. The build, from today

1. Remove `project.json` and `config.py`; read protected branches from the forge; the plan carries the rest.
   Done: PR 61 and 62.
2. Plan: repository by URL, scope, locked acceptance tests, plan branch, the ready check. Done: PR 61 (repos, ready
   report) and PR 63 (a card's `acTests`, `orchestra.lock` on `plan/p<n>`, children start from it and cannot change
   them, the check runs them, accept into the plan branch, land ends with one pull request into the base). The
   locked tests were removed again in plans 140 to 147 (`locked-tests-removal.md`): the child writes its own tests.
3. Drive: `db/` and `tickets/`; the harness writes the ticket CSV. Done: PR 64 (the hook keeps the ids of `db/` and
   `tickets/` from Drive's answers; new ledger copies go to `db/`; `orchestra.tickets` opens one issue per child with a
   hashed machine block and writes the ticket CSV, uploaded by its hash; spawn of a locked plan waits for both).
4. Child: `take` registers the issue and checks the match; its plan is approved by its scope. Done: PR 66 (the
   child's harness reads its issue block and hash from GitHub; the hook checks the downloaded ticket row at Drive's
   answer and keeps only the result; a mismatch pushes question 1 with the reason and stops; commits name #N).
5. CI: `harness ci` with the hard rules; the parent watches the PR (the doorbell). Piece 1 done: PR 67 (the issue
   format `harness-issue/1`; the registration as the first commit of the branch, named by the card plan's approval;
   commits start `#N <name>: `; a child adds files only inside its scope; `cli ci` checks it all from the branch).
   Piece 2 done: PR 68 (`lock` writes the CI workflow on the plan branch, pinned to the harness's main commit, and
   the parent's check refuses a changed one). Piece 3 done: PR 69 (spawn opens a draft pull request per child after a
   start commit and gives the watch call; the hook records the watch and started waits for it; accept makes the draft
   ready). Piece 4 done: PR 70 (the brief names the draft; question and handback become PR comments posted by the
   child's harness; `orchestra.doorbell` reads CI, failed rules and comments, records them, names the next step; a
   GitHub wake-up points to it).
6. Orders: signed one-way messages, checked at the notifications door, each unlocking one action. Done: PR 81.
7. End: every PR merged stops the children; form 2; archive; ledgers to `db/`; join. Done: PR 81.
8. Docs and the user's specs (13, 05) brought in line. Done: PR 81.
9. Children merge into main (PR 103): it replaces the plan branch of 2, `harness ci` and its workflow of 5, and
   form 2 of 7. CI is the project's own; the parent's own tests decide; accept merges; `close` ends the plan.

## 14. Decided by the user (2026-11-18)

- `project.json` is removed fully; each repository sets up its own protection, pipeline and checks.
- A plan names its repository by URL; the repository's CI is the gate.
- The parent writes the acceptance tests before the children start; they are locked.
  Changed 2026-11-24 (PRs 169-170): the child writes its own tests; the locked-test way was removed in plans 140 to
  147 (`locked-tests-removal.md`).
- Visibility does not matter, as long as the user's account can reach the repository.
- The ticket file is a CSV kept as a file in Drive `tickets/`; ledgers go to `db/`.
- Parent to child: signed one-way orders; child to parent: through git and CI only.
- 2026-11-19: a child's words go as comments on its draft PR, posted by its harness (probes A, B, C: auto mode
  refuses child-to-parent messages).
- 2026-11-19: the user's Allow in a form for each merge of a pull request at its head commit (PR 80; `gh` merges are
  refused), and for each `create_session` on a model other than Sonnet `claude-sonnet-5-5` (the model gate, PR 93).
- 2026-11-20: the talk of parent and child is comments on the draft PR and the issue (`talk.py`, PR 95).
- 2026-11-20: children merge into main: no plan branch, CI the project's own, the parent's tests decide and accept
  merges (PR 103); `close` replaces land and form 2.
