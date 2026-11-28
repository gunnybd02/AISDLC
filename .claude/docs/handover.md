# Handover: where the harness stands, and what comes next

Written at the end of a long session (it ran out of machine time) for the session that continues the work. A new
session cannot read the old chat; it reads this file. The frame of every plan is `docs/map.md`. Details not here are in `docs/architecture.md`,
`docs/live-test.md`, `docs/migration-map.md`, and, slowly, in the old chat (session `session_01EXL6xY5uGx26YMuQyXbhjh`).

## The model the user works by

- One **core**: a `.claude/` folder with the harness (this repository), its config and its one ledger
  (`state/harness.db`). Every session runs under it.
- The repositories a session works on (repoA, repoB...) are outside the core and never hold a harness of their own.
- On a PC, Claude Code is started in the core repository: its `.claude/settings.json` and `.mcp.json` switch the harness
  on. In the cloud, the environment's setup script installs the core at `~/.harness`; nobody clones it by hand.
- Never two harnesses, never two ledgers. A copy that is not the core gives way (`anchor.py`, `--project`).

## How the user wants the work done

- Explain simply and briefly; when asked "simpler", shorten again. English only, the form labels too.
- Before building: present the plan in a form (AskUserQuestion) with the question
  `Approve plan "<title>" (<pd-id> rev N)?` and the options "Approve", "Change plan", exactly as `plan_present` prints
  it, after presenting the plan through the harness. Build only after "Approve".
- After building: tests and doctor, a pull request, then ask in a form "Merge PR #N?" ("Allow" / "Deny") and
  merge it yourself on "Allow" (merging through the GitHub API works from a cloud session).
- Test live in a real cloud session when a change touches how sessions start; say plainly what was not tested.
- Never ask for a token or a secret in chat. No force push. All `.py` files are ASCII (Vietnamese as `\u` escapes).
- Short simple English, the result first, tables. Say plainly what was not checked.
- Models: Sonnet is the default (sessions and helper agents); Haiku for orchestra children; Opus only after the user
  approves it in a form.
- Never answer a form yourself, never merge without the user's "Allow", never work around a harness refusal.
- The Drive store only grows: never trash or move a file. Never write a Drive folder id or the user's emails into a
  repository file, a commit or a pull request.
- Do not create GitHub repositories (`create_repository` is off limits in the cloud); the user creates them, and the
  harness makes the first commit of an empty one (#123).
- A long session's ledger copy grows: one Drive upload carries about 3 MB gzipped. When `ledger export` nears it, hand
  the work to a fresh session (its ledger starts empty).

## What is built (all merged to main)

| PR | What it gave |
|---|---|
| #1, #2 | The block folders (`gear`, `hooks`, `mcp`, `assemble`, `utils`), one store, the plan lifecycle of spec 04 (ticket, desk, form, steps, files gate, verify, `step_done`, closing), commit guards, git rules P1-P8 (protected branches only, ask, kept in SQL), shipping (`git.commit`, `git.push`, MR form), releases (`boot.py` runs `state/live/<sha>`, `live publish` with "Allow") |
| #5 | `entry/install.py`: hooks and MCP server in the user's settings, so every session of a machine is governed |
| #6 | `boot.py cli tool find\|guide\|run`: the MCP tools from the shell, for a session that has none |
| #7 | `cli live update`: a running session takes the newest main after "Allow", no restart |
| #8 | The install allows the harness's own CLI in the user's permissions (auto mode blocked it) |
| #9 | SessionStart hook: a session starts on the newest main when its doctor is clean |
| #10 | The session-start message says how to reach the tools without the MCP server |
| #11 | One core: the repository's own wiring is back and gives way to an installed core |
| #15 | `anchor.py` at the repository root is the one file Claude Code runs; the doors are in `harness/entry/` (the three forwarders it kept in `.claude/entry/` were removed in #43) |
| #16 | The skill texts are in `harness/mcp/skill_docs/<name>/SKILL.md`, part of a release (a changed skill needs "Allow") |
| #17 | `nets/` and `tests/` are inside `harness/` |
| #18 | The first real skills: `start`, `plan`, `step`, `ship`, `close`, `refused` (working under the harness) and `harness-map`, `harness-rule`, `harness-action`, `harness-skill`, `harness-release` (developing it); the session-start message points to `start`; the doctor refuses a skill that names an action, block or skill that is not there |
| #19 | The skills are whole workflows, three files: `work` (any repository: gather context, plan, build, ship, close), `harness-dev` (the harness itself: gather context, plan, build, check, pull request, release) and `refused` (the lookup of every refusal); the session-start message points to `work` |
| #20 | The release a session start puts in force writes the start message's hint (`cli live hint`): a machine prepared with older code no longer names a skill the new release lacks |
| #21 | The ledger store on Google Drive: `run("ledger", "export")` copies the whole ledger (schema checked, named by session, time, commit and schema) and says the one Drive `create_file` call that uploads it; a commit's answer says the copy is due; the skill `store`; trashing, moving or renaming a Drive file asks the user (`drive.remove`, `drive.move`). The folder id is the environment variable `HARNESS_DRIVE_FOLDER`, never in the tree (the repository is public) |
| #22 | The ledger's copy goes to `.harness-export/` of the session's working folder (git ignores it): the Drive tool reads a file by reference only from a session's own folders, a temp folder is refused (found by the live check of #21) |
| #23 | The store's lifecycle (`utils/ledger/store.py`, rows of `pl_notes`): a copy has a record inside the ledger and a name that say ledger, number, session, reason, time and commit; a copy is due at a checkpoint (after a push or merge request, when a plan closes, or when the end of a turn is held: `store.unsaved`, once for the same work), no longer after each commit; the hook keeps that the store holds a copy when the Drive tool answers with its file; `run("ledger", "store_status")`. Also mends `git.commit`, whose answer failed after the commit was made (a name not imported, from #21) |
| #24 | A Drive call is known by what it is, not by its server's name: a cloud session can name a connector's tools by an id (`mcp__caaed075-...__create_file`), so the upload was not kept and the Drive guard did not see a trash or a move (found by the live check of #23) |
| #25 | Every function says what it takes and gives: type hints on all 555 functions, docstrings with Args, Returns and Raises; the data named in `utils/shapes.py` (`ApprovedPlan`, `Ticket`, `Receipt`, `PlanStore`...); the `hints` net keeps it. Files split to stay under 400 lines: `ports.py` (LedgerCore, DeskPort, TicketPort), `desk.py` (`item_checks.py`), `place_ops.py` (`write_ops.py`, `cmdlets.py`), `scan.py` (`command.py`, `dialects.py`) |
| #26 | Orchestra, part 1 (`docs/05b-orchestra-cloud.md`): the user's full spec 05 saved in four files; the card rules of spec 5.1 (`utils/orchestra/card.py`; several children may share a unit in the cloud); a plan with children opens a delegated ticket (grant, crew, a pending row per child) and no other plan opens beside it; block `orchestra`: `spawn` (the brief and the `create_session` call), `started`, `status`; `git ls-remote` is read-only |
| #27 | The shell reader knows `git ls-remote` reads only (found by the live check of #26) |
| #28 | Orchestra, part 2: a brief as a session's first prompt makes it a child; `take` opens its card plan by the parent's grant (no form) on `orch/p<plan>/<name>`; `push`, `question`, `handback` (the receipt `.harness/handback/<name>.json` committed and pushed); a child never asks the user, presents or closes a plan, asks for the maint grant, merges or pushes another branch (`child_guard`) |
| #29 | A project's tests never see the harness in force: `verify` and the test package drop `HARNESS_HOME`, `HARNESS_CODE`, `HARNESS_SESSION` (and the tests `CLAUDE_PROJECT_DIR`); before, the harness's own suite failed 22 tests in a governed session and wrote test plans into the live ledger (found by orchestra's live run with one child) |
| #31 | Units in `project.json` (`repo`, `path`, `verify`, `base`: any repository, or a folder of a shared one); orchestra gives a child its unit (clone, folder, test command, PR target); fixes from the live run: a child is never asked (the arbiter turns a question into a refusal with "go on", `child.no_keyboard`), its card plan waits for its handback, it keeps its role on a new ticket, the brief says to verify from the shell |
| #32 | Orchestra, part 3, the parent: `check` (the receipt on the child's branch, the AC behaviours, the tests rerun by the parent), `accept` (one pull request into the unit's base, through `gh api`), `reject` (3 rounds), `answer`, `forget`, `read`, and `land`, the final route (merge every pull request, a conflict stops it for the parent to resolve or reject, each unit's tests on the merged base, the plan closes delivered) |
| #34 | Orchestra, part 4: `release`, `remove` (one checklist the user ticks, then the `archive_session` calls), `digest`; the check-in for a child that dies silently; receipts kept out of the base (accept takes the file off the branch, the ledger keeps it); the skill `orchestrate`; the test leftovers `orch-probe/` and `.harness/handback/` removed from main |
| #37 | Orchestra fixes from the two-child live run: `accept` takes the receipt off the child's branch with a git commit and a branch push (the cloud's proxy refuses GitHub's file API); `take` starts a child's branch from its unit's base |
| #38 | A delegated plan is done only when every child's database is in the Drive store: copies carry the plan marker `orch.<plan id>.<child or parent>`; a child uploads at handback; the hook reads Drive's own search answer to verify each child's copy; `land` delivers and `remove` archives only verified children (a dead child only with the user's Allow) |
| #40 | From the live run of #38: a child's copy in Drive is recognised by its own harness id, which its receipt names (it differs from its cloud session id); `land` waits for GitHub's mergeability and does not call a refusal with a clean local merge a conflict; the Drive search is given in Drive's own query syntax |
| #42 | The remove checklist always has two choices: a question of one child also offers "Keep all", which archives nothing and wins over ticks (the form tool refuses a question with one option: found live) |
| #43 | The `## Plan` block follows the plan spec (04, sections 7.3, 8, 10): a bare heading, one line per item, overview and code first for a plan with code, the whole card on a child's line (so its criteria are shown and hashed), no Root line; `plan_present` answers the spec's head line, `plan_revise` only the changed lines. One entry folder: the forwarders of `.claude/entry/` are gone; a machine whose hooks still name `.claude/entry/boot.py` runs `python3 .claude/harness/entry/install.py` once |
| #44 | The ledger records every action by itself (`docs/12-ledger.md`): a schema version with one upgrade door (only the code in force upgrades); turns, prompts, tool calls, gate and tool spans; file writes and shell lines; skill loads, the session's epoch, project and release; tokens and cost from the transcript; upkeep (daily totals, pruning at 180 days, a daily backup); a closure row; `ledger.chain_check`, `ledger.annotate`, `ledger.usage_backfill`. A recording fault never blocks a call. A step no longer owes the tests of later steps |
| #45 | The plan cycle as spec 04 says (a new plan replaces the waiting one, a revision shows only what changed, card files counted, replaced test items drop old behaviours, a staged deletion commits); the recording tells the user from others (notifications and peer messages, `peer` spans), names guide and find, counts what the backfill writes; verify makes no ledger copy; `docs/map.md`, the map of the brain |
| #46 | A child's brief sends it to the ledger door (`ledger.db_query`), never the ledger file. (Its `send_message` allow rule did nothing and is gone again in #47.) |
| #47 | Parent and child talk through git, never by message (`05b-orchestra-cloud.md` 2b): a cloud child cannot message its parent (live checks 2026-11-17). A question and the receipt are pushed on the child's branch and the child stops; `reject` and `answer` push a note there and `spawn` opens a fresh session that reads it, its rounds kept. The `peer` span reads the notifications answer's strings, not its JSON text |
| #49 | Leftovers of talking through git: `started` points to `check`; the store step sends no message; `check` shows a question a child pushed |
| #50 | One owner per concept (`13-cloud-foundation.md`): `now`, `session_of`, `answered`, `ProblemsError` in contracts; one reader of the plan in force; the **owners net** (copied bodies, `ports.get` in actions, `run(...)` naming no action); orchestra `limits` {children, rounds} in `project.json` |
| #51 | Spec 13 gaps closed: a broken harness blocks only a tool call; a gear fault is a verdict (`gear.fault`, `gear.fault_after`); the english net; the imports net refuses third-party packages, code from text, `sys.path` use and unnamed entry imports; fitness tests for a new detector (4 files) and a new action (1 file) |
| #52 | Pipelines stand alone (spec 13 section 7): `extends` is refused, the engine puts the floor under a plan's pipeline, the doctor reads every pipeline file and names unknown gears |
| #53 | A unit's pipeline comes from the config (spec 13 section 11.6): `units.<name>.pipeline` in `project.json`; a plan runs the floor plus the pipelines of its services; the doctor names a unit whose pipeline has no file |
| #54 | When rows (spec 13 section 7): a row `code, verdict, why, when, test` matches the facts of rule actions; translators declare their vocabulary (READS for the port facts they read); the git rules are when rows, `gear/detect/git.py` gone, every git verdict and message kept; a stricter row (a force push anywhere) needs no Python |
| #55 | Every command check is a when row: commit, the server's write actions, Drive, agent files, the child and the plan files describe in `gear/translate/` and their rows decide; every rule action names its kind; an action that must be judged and meets no row is asked (`rule.unmatched`); only the content and state detectors remain |
| #57 | Publish on merge, with a fallback: `live update` puts merged main in force with no form (the merge was the user's word; files not tracked under `harness/` stop it); after a merge tool merges the harness's own repository, the hook does the update by itself. Each publish keeps `state/live/previous`. `anchor.py` holds the fallback: a release whose hook crashes twice is left for the previous one and listed in `state/live/bad` (no update puts it back); the anchor's own MCP server `fallback` (`rollback`, `status`, in `.mcp.json` and the install) never loads a release, and the hook lets its calls pass, so a release that refuses everything can still be rolled back. One step back only |
| #58 | A guards-off grant lifts the checks, never the recording: the hook runs the harness under a grant with the verdict waived (`contracts.waived`), so prompts, calls and form answers (an "Approve") are kept; a broken harness still passes. Each turn names the first plan in force in it (`pl_turns.plan_id`) |
| #61 | Repositories by URL (`system.md`): a plan names its repos ({url, base, verify, path, pipeline}), limits and banned words, all shown in form 1; a plan with repos is kept only from a clone of one and takes its test command; protected branches come from GitHub (`utils/forge/protection.py`, kept 10 minutes, never fewer than main and master, plus the plan's bases); `config.py`, the config net and every reader of `project.json` are gone; the doctor reads `HARNESS_LEDGER`; a ready line per repo in the plan block. The file `project.json` stays until a release without readers is in force, then a small plan deletes it |
| #62 | Fewer asks: the hook reads Claude Code's `permission_mode` and `tool_use_id`; in auto mode a command the reader cannot see whole runs with no ask (`shell.after`), its repositories snapshot before (`utils/shell/after.py`, kept under the call id) and compared after: a changed file the plan does not name is told at once (`plan.outside_after`, `plan.none_after`, a PostToolUse block) and holds the turn (`stop.outside`). `git push` and a new branch at HEAD are read. Under a grant, the hook's trace keeps the agent's words, the file and the command (masked with a copy of the mask's shapes); a crash names the way out. `project.json` is deleted |
| #63 | Sessions build part 2 (`system.md`): a card names `acTests`, the acceptance tests the parent writes (form 1 shows them as locked); `orchestra.lock` commits them on `plan/p<n>` from the base and keeps their hashes (`utils/orchestra/locked.py`); spawn needs it; a child starts from the plan branch and its add file / add test doors refuse a locked file; the check finds a changed locked file by hash and runs the acceptance tests (alone with a `{test}` command); accept opens the child's pull request into the plan branch; land merges there, tests there, then opens one pull request into the base and closes the plan only after the user merged it. Cards without `acTests` work as before |
| #64 | Sessions build part 3 (`system.md`): the store has `db/` and `tickets/` folders, whose ids the hook keeps from a Drive answer under the store folder (a made folder or a search listing; `store.place`, `store.placed`); new ledger copies go to `db/` (older ones stay) and the children's copies are searched in both; `orchestra.tickets` (after lock) opens one GitHub issue per child with its card and a machine block hashed with sha256 (`utils/orchestra/issues.py`), then writes the ticket CSV `<plan>__<sha>.csv`, one row per child, which the model uploads by its hash and the hook records; spawn of a locked plan waits for the child's issue and, with a store folder, the uploaded ticket; the brief and the card block name the issue and the ticket file for part 4 |
| #65 | Ledger copies are gzipped (`<name>.db.gz`, `application/gzip`): the ledger passed 3.3 MB and one Drive connector call carries about 3.1 MB of file, so copy 9 was refused. The schema is checked before the gzip; a gzipped copy over 3 MB is refused with its size; the hook knows `<name>.db.gz` as copy `<name>.db`; the children's copies match `.db` and `.db.gz` |
| #66 | Sessions build part 4 (`system.md`): a child whose brief names an issue and a ticket file registers at `take` (`utils/orchestra/register.py`). Its harness reads the issue from GitHub and checks the machine block against its own sha256, the brief's sha and the card; the child downloads the ticket once with the Drive tool and the hook, at that answer, hashes the content, checks this child's row and keeps only the result and hashes (never the file). Both green: a registered row and the card plan; a mismatch pushes question 1 with the reason on the child's branch (the parent's check reads it) and the child stops. A child's step commits end with (#N). Children without an issue take as before |
| #67 | Sessions build part 5, piece 1 (`system.md` section 6): issues in one format, `harness-issue/1` (title `[p<plan>] <name>: <goal>`, seven sections in order, a block with format, path and tests; the child refuses another). `take` commits the registration (`.harness/register/<name>.json`) as the first commit of the child's branch, pushes it, and the card plan's grant names that commit. Every commit on a child's branch starts `#N <name>: ` (steps, question, handback, the parent's send-back and answer). A registered child's `add file`/`add test` stay inside its card's change and tests. `python3 anchor.py cli ci --base --head` (`utils/orchestra/ci.py`) checks branch, base, issue, registered first, subjects, marks, secrets, scope and locked tests from the branch alone, with no session or ledger. Not built yet: the workflow file, the draft PR and the doorbell |
| #68 | Sessions build part 5, piece 2: `lock` also commits the CI workflow `.github/workflows/harness-ci.yml` (`utils/orchestra/workflow.py`) on the plan branch, one per repository: on a pull request of `orch/p<n>/*` into `plan/p<n>` it gets the harness at the main commit of the parent's harness clone (new port `harness_source`, `cli_live.source`: https URL with no credentials), runs `harness ci` with a read-only token, then each child's unit test command in its folder. Its sha256 is kept in the lock; the parent's check names a changed workflow CHANGED. Not run on GitHub yet: that needs a child's pull request (piece 3) |
| #69 | Sessions build part 5, piece 3 (`utils/orchestra/draft.py`): for a plan with locked tests, `spawn` (now a write action, rule `action.orchestra.spawn`) pushes a start commit (`.harness/notes/<name>/start.md`, `#N <name>: start`) and opens one draft pull request into the plan branch (`draft: true` sent typed: `github.words_of`), then gives the `subscribe_pr_activity` call before the `create_session` call. The hook records the watch from that tool's answer (not when it says another session or agent watches); `started` refuses until the draft is watched. `harness ci` skips the start commit and is WAITING (exit 0) on a branch with only it. `accept` marks the draft ready (GraphQL) instead of opening a PR; the receipt-removal commit starts `#N <name>: `. Not run live yet: the real watch answer, a real draft and Actions run |
| #70 | Sessions build part 5, piece 4. Live probes A, B, C (2026-11-19) proved auto mode refuses a child's `send_message` to its parent, even pre-approved or allowed in `.claude/settings.json`; the harness had no part. So: spawn opens the draft before the brief, which names it; the child's `question` and `handback` are pushed and also posted by its harness as comments on the draft (`draft.say`, marker `<!-- harness-comment -->`, recorded `child.said`). `orchestra.doorbell` (`utils/orchestra/doorbell.py`) reads each draft on GitHub itself: the `harness-ci` check run of the head commit, the FAIL lines of a red job's log (`github.text`), new comments, the tip; records `ci.result` and `child.comment` (from, to) once; names the next step (wait / reject with the rules / answer / check then accept). A GitHub event in a parent's prompt gets a line naming the doorbell. Not run live yet: the real wake-up text, a real job log |
| #73 | Live run p17 (issue 71, draft PR 72, both closed): lock, CI workflow, issue, Drive ticket, draft PR, watch, the first Actions run and the doorbell worked for real; the child stopped at registration because Drive's download answer holds no content and says "saved to <path>" of a `tool-results` folder. `register.ticket_seen` now reads such a file (only under `~/.claude/projects/*/tool-results/`), checks the ticket row, keeps the result, and deletes the file. Other live findings, not fixed yet: the Stop rule wants a green verify of the parent's locked test (red by design); a GitHub wake-up comes as a notification, so the hook's doorbell line never shows; a new draft is red at once (tests run before any code); the brief names the parent's harness id, not its cloud id |
| #76 | Live run p19 (issue 74, draft PR 75): registration, all 9 `harness ci` rules in Actions, code, handback comment, doorbell, check all worked; accept stopped because the cloud proxy refuses GraphQL (403). Fixed with the four findings of #73: `draft.ready` tries GraphQL, then `repos/<repo>/pulls/<n>/ccr/ready_for_review` (the proxy's route); `lock` deletes the parent's untracked copies of the locked tests after the push (a tracked one stays and is named); the brief names the parent's cloud id (`CLAUDE_CODE_REMOTE_SESSION_ID`, `cse_` read as `session_`) beside its harness id, which the receipt keeps; the doorbell line also follows a `ReadNotifications` answer that holds a GitHub event; `harness ci` writes `code=yes/no` (`ci.has_code`) to the job output and the workflow's test steps run only on yes, so a draft is not red before any code. Still open: the merge tool is not gated by the harness |
| #80 | The merge gate (`utils/forge/merges.py`, `gear/translate/merge.py`): a merge tool call of any server (`*__merge_pull_request`) is refused (`merge.no_pass`) until the ledger holds the user's one-use pass for exactly that pull request at its `expectedHeadSha`; the refusal gives the form question `Merge PR #<n> of <owner>/<repo> at <sha12> [g<code>]?`, the user's Allow writes the pass (`pl_asks`), and a merge that merged uses it. No full head sha is refused (`merge.no_head`); `gh pr merge` and `gh api .../pulls/<n>/merge` are refused (`merge.shell`). Land's merge into the plan branch stays inside the harness (the approved plan covers it); its plan PR into the base goes through the gate. Live run p22 before it (issue 77, PR 78, plan PR 79 closed unmerged) proved the fixes of #76 for real |
| #81 | Sessions build parts 6 to 8 (`system.md`). Orders (`utils/orchestra/orders.py`): `orch <plan> | child <name> | issue #N <sha12> | round <n> | kind fix|answer|stop | mac <hmac>` and a body to `end of order`, signed with HMAC-SHA256 and a key per child made at spawn (`orderKeys`), carried in its card block with the parent's cloud id and the rounds. `reject` and `answer` still push the note and give the `send_message` call with the order; the hook records `order.sent` and the next round. The child's hook checks orders in a ReadNotifications answer or a prompt (cloud id in the text, plan, child, issue, next round, mac), records `order.received`; fix and answer reopen the card plan, stop ends it. Rows `child.waiting` (after handback or a question nothing changes until a valid order) and `child.stopped` (only export and upload). The end (`utils/orchestra/ending.py`): land gives one stop order per accepted child, then form 2 `End plan N: merge ..., delete ..., archive ... [e...]?`; its Allow writes the merge passes of the plan PRs at their heads; after the merge land deletes the branches (one GitHub keeps is named), gives every `archive_session` call (earlier sessions too) and closes. `ledger join` (`utils/ledger/join.py`) merges copies into `memory.db` beside the ledger, each row once by uid or key; `db_query` with `memory: true` reads it. Specs 13 and 05b brought in line, 05 PC specs pointed. Not run live yet: live run 4 |
| #84 | Live run p25 (issue 82, draft PR 83): the fix order reached the child as a `<cross-session-message from-session=...>` in its ReadNotifications answer, indented, and checked out; the child made its fix but could not push it, as the send-back note commit on origin was not in its copy and a child may not pull. Now `utils/orchestra/catchup.py` takes in exactly the commits that change only the child's notes folder (a fast-forward, or its own commits replayed on top; any other commit is refused, nothing changed), at a valid fix or answer and before each `orchestra.push`. The brief says orders come signed in the notifications and the child waits after its question or handback |
| #87 | Live run p27 (issue 85, draft PR 86): the fix order was taken and the catch-up fast-forwarded the child onto the note commit, but its step_done refused (the repository moved since the plan's last commit), and a CI job ran the tests of the registration commit after code was pushed (harness ci read the branch tip). Now `catchup.taken` keeps each move (`caughtUp`: from, to) in the child's ticket and step_done follows those moves only; `harness ci` takes `--sha`, the commit under test, which the workflow passes as the pull request's head sha, and `ci.check`, `has_code` and `report` judge that commit |
| #91 | Live run p29 (issue 88, draft PR 89, plan PR 90 merged into main by form 2): fix, answer and stop orders were sent, recorded and taken; the catch-up worked; form 2's Allow let the merge gate pass the plan PR; the child uploaded its ledger after the stop order. Fixed after it: the harness's own handback and question commits count as moves (`catchup.expected_after`, used by step_done); a child's `git.commit` writes `#N name: ` (`child_subject`); land's own files leave out the cards' acceptance tests; `ledger join` knows gzip by its first bytes (Drive saves downloads as `.bin`). Not yet proven: land's own branch delete and archive calls, and the join of real copies; the shell gate refuses `gh api` on a `git/refs` path, so branches orch/p29/hello and plan/p29 stay for the user |
| #93 | The model gate: children ran on Opus because spawn named no model, so they copied the parent's. Now spawn's `create_session` call names Sonnet `claude-sonnet-5-5` unless a model is named, and every `create_session` call goes through a gate (`utils/forge/sessions.py`, `gear/translate/session.py`): no model is refused (`session.no_model`); another model is refused until the user allows exactly that call in a form (`session.no_pass`, one Allow is one session; `merges.held` reads the pass). Not gated: subagents of a session (the Agent tool) and scheduled tasks. Not yet proven live |
| #95 | Talk in comments (the user's word after live run 6 merged `.harness/notes` and `.harness/register` into main): every message between parent and child is a comment with a harness marker (`utils/orchestra/talk.py`, secrets masked). Every child gets a draft PR on an empty start commit `#N name: start`; the registration is a comment on the issue, and `harness ci` reads the issue from the start subject and the oldest registration comment (a `.harness` file now fails scope); question and handback are an empty signal commit plus a comment naming it, the receipt a JSON block; send-back and answer are comments of the orchestrator; the catch-up is gone, since the parent never writes on a child's branch after the start. Not yet proven live: a draft on an empty commit, the Actions token reading issue comments |
| #98 | Live run p37 (issue 96, draft PR 97; the child on Sonnet): the draft opened on the empty start commit, the model gate let the Sonnet call through, the child registered, built and handed back by comments in about a minute, and the Actions token read the issue comments. It stopped there: the cloud adds a footer (`---`, Generated by Claude Code) under the harness marker of every comment, so `harness ci` failed registered and the doorbell took the handback as a GitHub login. Fixed after it: `talk.read` takes the last marker anywhere and the words stop at it; `hooks/forms.given` reads a multi-select answer given as a list (the remove checklist's answer had never reached the harness); the brief and `started` say question and handback are comments |
| #103 | Children merge into main (the user's design after live run 8): no plan branch; a child branches from main and its MR goes into main. CI is the project's own (a plan may write CI files as normal work; the harness never adds one): `doorbell.ci_state` reads every check run and status (red, running, none, green; none skips the phase). `lock` keeps the tests' text and hash in the ledger and pushes nothing; the start commit adds a locked copy; the child's harness refuses drift at take and push. `check` waits for CI, merges the newest base in and runs the parent's own copy; `accept` (`land.accept`) merges at the tested commit, gives the stop order and the archive call; `close` replaces land and form 2. Gone: `ci.py`, `workflow.py`, `ending.py`, the ci door. Not yet proven live: the merge into main through the proxy, GitHub's automatic delete of head branches |
| #106 | Live run p42 (draft PR 105 merged into main; the child on Sonnet): the merge into main through the proxy, the no-CI skip, one send-back, the stop order and close worked. With no CI no event woke the parent: `doorbell.later` now names a 3-minute `send_later` check-in. The probe files left main. GitHub's automatic delete stays off in the repository's settings |
| #107 | The project CI of AISDLC (`.github/workflows/ci.yml`, on pull requests into main): gitleaks, then the doctor (0 errors) and the harness suite on Python 3.13. Green on its own pull request |
| #110 | Live run p45 (issue 108, draft PR 109; the child on Haiku): the model gate refused Haiku until the user's Allow; the child asked its question before any code and took the answer; the doorbell waited for the project CI before check; accept merged into main; the user ticked the child in the `remove` checklist, archived once its ledger copy was in the store; close delivered. The child cost $0.06. Follow-up: a question is answered whatever CI does (the question had waited about 4 minutes for CI on its empty commit); the probe files left main; old docstrings name the current flow |
| #113 | Live run p47 (issue 111, PR 112; the child on Haiku): the doorbell named answer while the project CI still ran on the question commit (the ledger's ci.result: running), about 25 seconds from question to answer; the handback still waited for green CI; accept merged into main; the `remove` checklist and close as in run 10. The child cost $0.07. Its stop-time ledger copy is labelled manual, not stop. The probe files left main |
| #114 | The ledger export takes the reason stop, which the stop order asks for (run 11's copy fell back to manual); the export summary lists `store.REASONS` itself, and a test checks every reason a harness text names. The unused `added_between` left `staged_diff.py`. The shell guard refuses any line naming that path (a word git in an argument), so the file joined the plan by a revision through the MCP door |
| #117 | Live run p51 (issue 115, PR 116; the child on Haiku): told to try once to edit its locked test, the child was refused by the plan-file guard ("The approved plan does not name this file") and quoted it in its question; its branch held no change to the test, and check found the locked test unchanged before accept merged into main. The drift checks at take and push did not fire, as nothing drifted. Its stop-time ledger copy is named `__stop__` (PR 114). The child cost $0.14. The probe files left main |
| #118 | Harness plans through the MCP door: `plan_present` roots a plan that names `.claude/` files in the harness home's clone (`HARNESS_HOME`) when that clone's origin is one of the plan's repos; other plans keep the server's folder. Before, the MCP door always rooted in the session's folder, where harness files are never committed (`commit.agent_files`), so harness plans went through the shell door and its word guard |
| #119 | Drive as the core store (the user's design): `store/<project>/P<plan>-<title>/` holds the parent's final ledger copy (`plan-close`), and `<child>/` in it holds that child's ticket CSV (now one file per child) and its final copy (`stop`); every other copy stays in `db/` as the safety net. `utils/ledger/layout.py` owns the paths (`run_path`, `path_words` for the find-or-make calls, `placed` for the hook); the brief carries the child's path; close and remove search the whole store (`in ancestors`). Old `db/` and `tickets/` files stay. Presented and built through the MCP door (PR 118) |
| #122 | Live run p55 (issue 120, PR 121; the child on Haiku) proved the Drive layout: tickets named the three levels to find or make, the model made `AISDLC/`, `P55-live-run-13-the-drive-project-folders/` and `upper/`, and the hook kept each id; the ticket CSV went to `upper/`; the child's handback copy went to `db/` and its stop copy to `upper/`; the parent's plan-close copy went straight to the plan folder (its id already known). The child cost $0.04. The probe files left main |
| #123 | A new project starts inside the harness: step_done makes the root commit of a new repository (`utils/git/facts.new_repo`: no commit here and no branch on its remote), on main too, since nothing is there to protect; the user then pushes main with `git.run`, which asks in a form. A remote that holds any branch keeps main protected. Found when the empty repo Aegis could not get its first commit |
| #124, #125 | The secret block (the user's design): keys from a `.env` file in the root of the Drive store live in the vault, `state/secrets/` (read.state guards it), and the model uses them by name only. `secret.expect` names the Drive file; `run_hook` keeps its next download in the vault and records and shows it as key names only (`updatedMCPToolOutput`); `secret.keys` lists names; `secret.run` gives keys to one command whose program the key's `# use KEY: programs` line names, and masks the value, its base64 and its hex in the output. Hidden by rules, not by a wall: HTTPS tokens belong in network secrets, GitHub in the GitHub connection. `env.example` in the Drive store's root shows the format. The live test of PR 124 hid the download but kept no key: Claude Code saves a downloaded file to its tool-results folder and answers with the path. PR 125 reads that saved copy and deletes it, so no copy stays on disk; the live test then kept the keys and masked them |
| #126, #127 | One vault space per project (the user's design): each project's keys come from `env/<project>.env` in the Drive store and live in `state/secrets/<project>.json`; loading one project replaces only its own keys. `secret.expect {fileId, project}`, `secret.keys {project?}`, `secret.run {project, keys, command}`: only the named project's keys reach the command, and every loaded value is masked. Nothing loads at session start; keys load only when the user asks. The live test showed the old flat `vault.json` listed as a project named vault; the next PR deletes it on the next vault call and reserves the name |
| next | The store as one tree per project (the user's design): every ledger copy and ticket goes under `<project>/`, a plan's into `P<plan>-<title>/`, a child's into its `<child>/`; a copy made with no plan open goes to the project folder. Short Drive names, still gzipped: `<scope>-<why>-<UTC date>-<time>-<number>.db.gz` (scope child, parent, plan or session; `layout.scope_path`, `layout.short_name`); the long name stays the record's title and the local file's name. A ticket is `ticket.csv`, its upload known by its sha256. The parent finds child copies by the child's folder. `db/`, `tickets/` and `env/` take no new file (old files stay, not migrated); keys live in `<project>/.env` |

About 713 tests pass (1 skipped, Windows only); doctor: 0 errors.

Learned in #62: one session asked the user 72 times, all for commands the reader could not see whole (inline
scripts, loops, `$VAR` paths, `python3 -m unittest`, `git checkout`, `git push`). A hook's "ask" reaches the user even
in auto mode; only the harness can stop asking. And a word git in a shell argument (a plan's text, a grep pattern) is
read as git run by another program: say "a push", or use the Grep tool.

Learned in #61: the release in force runs its own copy of `harness/`, but reads the other files of the home (such as
`project.json`) from the home's working tree. Deleting one there broke the live harness at once; the fallback could
not help, since the previous release read the same file. A grant (the form still works on a broken harness) restored
it. Never remove a home file a release in force still reads.

Learned in #57: a guards-off grant made the hook pass everything without recording, so an "Approve" given while the
guards were off was lost (fixed in #58). And harness work is done in the home clone (`~/.harness` in the cloud): from
another clone of this repository, `step_done` refuses `.claude/` files as a unit's agent files.

## The cloud, as it runs now

- The user's Default environment has a setup script: clone this repository to `~/.harness`, run
  `.claude/harness/entry/install.py`. Every new cloud session is governed without selecting this repository.
- Cloud machines are prepared ahead of time. The SessionStart hook brings the harness to the newest main when the
  session begins. Changing the setup script (even a comment) makes the cloud prepare fresh machines.
- The MCP tools load reliably only from a repository's `.mcp.json` (the cloud's supported way). A session on this
  repository has them; a session on another repository may not, and then uses `anchor.py cli tool ...`.
- Checked live: install, refusal before a plan, update at start, MCP and shell tools, presenting a plan, one core with
  this repository cloned. **Not checked live:** the flow after a real "Approve" click (edit, verify, `step_done`,
  delivered); test sessions run alone and cannot answer a form. The first governed session with the user does it.

## Facts found, worth keeping

- A cloud session's machine is temporary: its ledger is lost when the session idles long, is archived or deleted, or
  runs out of time (this one did after two days). Only what is pushed to GitHub survives. Ledger sync across sessions
  is postponed by the user's decision.
- `claude --bg` (spec 05's way to start a child) fails in the cloud: "Workspace not trusted", and nobody can click the
  trust prompt. `claude agents --json` works; headless `claude -p` starts without the prompt.
- Subagents (the Agent tool) run in the parent's session, but every hook payload of a subagent's tool call carries
  `agent_id` and `agent_type`, and there are SubagentStart / SubagentStop events: the harness can tell children apart.
- A cloud session can open other cloud sessions with a tool (`create_session`), each on its own machine with its own
  ledger; the harness code cannot start them itself.
- This cloud connection cannot delete branches on GitHub (403); merging and pushing work.

## The folder layout the user asked for

`anchor.py` at the root, and everything that runs in one folder, `harness/` at the root (since #148; before it,
`.claude/harness/`): `entry/`, `gear/`, `hooks/`, `mcp/` (code in `skills/`, texts in `skill_docs/`), `assemble/`,
`utils/`, `nets/`, `tests/` (a rule row names its test as `harness/tests/<block>/test_x.py#test_y`). A release is the
`harness/` folder. `.claude/` is only the home: `settings.json`, `project/`, `docs/` (a doc fix must not be a new
release) and `state/`. Run from the repository root: `python3 harness/tests/parallel.py` (every core, about 70 s; CI
runs `python3 -m unittest discover -s harness/tests -t .`) and the doctor `python3 harness/entry/doctor.py`. A harness
plan's repo verify is `["{python}", "harness/tests/parallel.py"]`.

## Where we are now (2026-11-23)

**Done (all merged on main):**
| PR | What |
|---|---|
| #123 | `step_done` makes the first commit of a brand-new empty repository (used to start gunnybd02/Aegis) |
| #124-#127 | The `secret` block: a project's keys from `<project>/.env` in the Drive store live in a hidden vault (`state/secrets/<project>.json`); `secret.expect`, `secret.keys`, `secret.run` with masked output and `# use KEY: programs` lines; keys load only when the user asks |
| #128 | The store is one tree per project (below); `db/`, `tickets/` and `env/` take no new file (old files stay, not migrated: they were tests) |
| #130 | A copy is a slice, not the whole ledger: a plan, parent or child copy holds the rows from its plan's first event on; a session copy the rows since the previous stored session copy (`export.sliced`, `layout.since_of`; the record says `since`). `ledger.join` rebuilds the whole, each row once. Copies stay small however long a session runs. Live (2026-11-23): the long session's whole copy had reached 3.01 MB and was refused; after the merge its session slice was 233 KB (`AISDLC/session-push-...-84`) and a plan copy 190 KB in its plan folder (`AISDLC/P68-.../plan-push-...-85`), holding one plan revision and none of the session's 135 commits |
| #132 | The hook knows an uploaded `ticket.csv` by the hash of its content: Drive's app fills the `sha256:` file reference in before the hook sees the call, so the hook hashes the base64 content (`store.content_sha`). Found by the first Aegis live run (P69 stopped at spawn); proven by the second (P71) |
| #133 | Orchestra autopilot, part 1: a child card names its model type (`sonnet`, `haiku`, `opus`, `fable`; `utils/forge/sessions.MODELS`), the form shows it and the plan's Approve is the consent (spawn keeps a one-use pass for exactly that call: no second form); `tickets` locks the tests itself; tests run with no bytecode (no `__pycache__` send-back); `doorbell` is the autopilot (check, then accept or send back with the check's reason; `utils/orchestra/autopilot.py`); the hook closes the plan when it sees the last child copy and makes the parent's plan-close copy (`land.close_when_done`); the Stop hook makes the turn-end copy itself (`utils/ledger/copies.py`, one owner of a copy); a drill runs a whole orchestra plan with GitHub and Drive faked (`tests/e2e/test_drill.py`) |
| #134 | Three fixes from the P76 live run: the child makes its draft ready at its handback, before it pushes (`draft.ready_pr`, one owner; the parent's check keeps its fallback), so one doorbell ring merges it; `started` gives a check-in that rings the doorbell; the commit gate lets `merge --ff-only` and `pull --ff-only` through (no commit; on a protected `main` the protected-branch rule still asks the user) |
| #135 | Autopilot part 2a: the hook fills the child's `create_session` call. Spawn keeps the whole call in the ledger (`utils/forge/fill.py`, `pl_notes` `fill.call`) and answers a short call: the title and a fill tag `harness-fill:<12 hex>`. `run_hook` finds the tag, judges the kept call (the model gate sees the real model and brief) and answers `allow` with `updatedInput` (`HookIO.with_input`, passing the arbiter's own decision); after it ran, the tag is used. A tag that cannot be filled (unknown, used, another tool or session) is refused by `fill.unknown`, so it never reaches a tool |
| #136 | Faster verify: the secret mask's password-in-a-URL shape had an unbounded scheme (`[a-z][a-z0-9+.-]*://`), quadratic on a long line with no `://` (30 s for 70,000 characters, in tests and in live hooks); the scheme is now at most 32 characters, in `utils/ledger/mask.py` and in the hook entry's copy. `tests/parallel.py` runs every test module on every core. A full run: about 350 s before, 230 s with the mask fixed, 88 s on the runner (4 cores, 758 tests) |
| #137 | Orchestra mode opens for the harness repo. A child of it took its card in the session's checkout, so its first commit of harness files was refused (`commit.agent_files`: they are committed only in the harness home's clone). `utils/plan/home.py` owns finding the home's clone for a repository URL; `plan.root_of` (a parent's harness plan) and `orchestra take` (a child) both use it, so a child of the harness repo works in its home's clone. Children of other repositories work as before |
| #141 | Built by the orchestra child `verify` (Haiku, plan 85), checked with the locked tests and merged by the autopilot: `verify.fast_command` turns a plain `unittest discover -s S -t T` into `fast.py --top T --start S --map M --changed ...` (or `--full`), any other command as given; `verify.changed_files(root, base)` (the branch's, uncommitted and new files); `verify.run` swaps only when `utils/plan/fast.py` exists, so with no runner it runs as before; `cli verify --full` |
| #142 | Two blockers of the first orchestra run on the harness repo: `take` told a child to search Drive for its ticket by its local name, but it is stored as `ticket.csv` in its folder (`register.ticket_words` walks plan folder, child folder, `ticket.csv`); the cloud's harness home is a single-branch clone, so `take` could not stand on the child's branch (`switch` fetches it by name, `--no-track`) |
| #143 | A revision during a run renumbered the plan (85 to 86), and spawn named `orch/p86` and `P86-` while issues, branches and tickets said 85: `tickets.number` (the `rootId`, kept across revisions) names an orchestra run and its store folder (`crew.delegated`, spawn, draft, review, cleanup, synced, `layout.scope_path`). The `digest` line still prints the latest number (display only) |
| #144 | `take` tells a child of the harness repo where its plan works (the home clone): the runner child wrote in its session's checkout and was refused, then asked (live run of plan 85) |
| #145 | The move out of `.claude/`, part A (nothing moves yet): the harness runs from `.claude/harness/` or from `harness/` at the repository root. `release.work_code` (the one owner of where the work tree's code is) and `home_of`; releases, the build, the update and the ledger's in-force check use it; the entries find their home in both layouts; the nets read only `harness/` of a repository root (as of a release) and find the anchor beside it; the anchor's write guard and a plan's harness files cover both layouts. `tests/e2e/test_root_layout.py` runs a copy in the new layout. Next: the user's `anchor.py` edit, then part B (the move) |
| #146 | `agent.anchor` asks instead of refusing (the user's choice): a session writes `anchor.py`, `.claude/settings.json`, `.mcp.json` or `.claude/entry/boot.py` only after the user allows it in Claude Code's prompt, so the move's `anchor.py` edit can be made in a plan |
| #147 | The anchor finds `harness/` at the repository root: with no release in force, `code_dir` runs `work_tree(home)` (the home with `.claude/harness/`, else the root with `harness/` beside it), the user's text. `test_root_layout` checks the fallback in both layouts. Next: part B (the move) |
| #148 | The move, part B: `.claude/harness/` is now `harness/` at the repository root; `.claude/` keeps only the home. The tests name the code folder (`CODE_DIR`) and the home (`HOME_DIR`) apart. The layout check reads `harness/__init__.py` (`release.holds_code`, and the anchor's `work_tree`), because a pull of the move leaves ignored `__pycache__` folders in `.claude/harness/`. CI, the docs and the cloud setup line (it runs `install.py` from whichever place exists) name the new place. A moved file reads as all-new lines to the secret check (`--no-renames`), so the three fake secrets of the secret and GitLab tests are built from two pieces |
| #149 | A harness child works in its own checkout: `take` moves a child of the harness repo to the home's clone only when its card changes the home's files (`.claude/`, `home.needs_home`); a card of `harness/` files stays in the session's checkout, so a child never edits the live home for code that commits anywhere |
| #153-#155 | Plan 93, three children of the harness repo, each in its own checkout, each merged by the autopilot after the parent's locked tests: `fast` (Sonnet, #153) `utils/plan/fast.py` runs each test module in a process of its own on `-j` workers, keeps a JSON map of the files each module opened and whether it started a process, and `--changed` picks the readers, the process modules and the new modules; `mapdir` (Haiku, #154) `verify.map_path`: the map lives in the clone's git folder; `digest` (Haiku, #155) the digest names a run and its branches by `tickets.number` |
| #159-#160 | Plan 94, two children, each merged by the autopilot after the parent's locked tests: `fastfix` (Sonnet, #159) `fast.py` starts each module with `PYTHONPATH` and `PYTHONSAFEPATH` taken out of its environment and `PYTHONDONTWRITEBYTECODE=1`, so the tests' own processes behave as in the plain suite; `may_read_tree`: a process counts (its module always runs) only when it runs Python, works in the tree, or gets a tree path (git in a temp folder does not); `restop` (Haiku, #160) `orders.stop_sent`: the doorbell gives a merged child's stop order again until the hook saw it sent |
| #165 | Plan 95 (part 2b), child `fillcore` (Sonnet), merged by the autopilot after the parent's locked tests: `fill.complete()` puts in a kept call the recorded Drive id of a store folder named by path (`{"storePath": [...]}`) and the base64 content of a file named by `sha256:<hex>:<path>` (hash checked); `fill.problem()` says why a tag cannot be filled, and `run_hook` adds it to the gate's reason. Nothing calls the new forms yet: `copyfill` and `folderfill` were dropped (below) |
| #169-#170 | Plan 96, children write their own tests (the user's choice), built by two children with no test written by the parent, each merged by the autopilot on its first check: `freetests` (Haiku, #169) `files.is_test` (a `tests`, `test` or `__tests__` folder, or `test_*`, `*_test.*`, `*.test.*`, `*.spec.*`) and `free_test`: a child's card plan (`child.card_plan` sets `freeTests` and `lockedTests`; a model cannot) lets it write and commit any test file of its unit, locked tests apart; `grants.not_locked` lets the add doors take any test file for a registered child; a code file outside the card stays refused. `accheck` (Sonnet, #170) spawn registers a child by its issue with no lock, and `started` waits for its draft's watch; `utils/orchestra/proof.py`: the check of a card with no `acTests` keeps each AC's tests (text and hash, `pl_notes` `proof.test`, the ticket's `proof`), names every older test file the child changed (run too with a `{test}` command), and names an AC with no green test. The parent's own step: `proof.older` uses `files.is_test` (one owner; the two children were built side by side), and the skills and spec 05b say the new way |
| #174-#175 | Plan 97, autopilot part 2b: the Drive calls are short calls the hook fills (`fill.complete()`, #165), each child merged by the autopilot on its first check with no test written by the parent. `folderfill` (Sonnet, #174): `layout.path_words` says only the first level not known, as two short calls (`level_words`: `search_files` with a tag as its query, `create_file` with a tag as its title), each kept whole with the real parent id; `layout.placed` adds the next level's short calls to its note when a Drive answer records a level; `issues.upload_words` gives each `ticket.csv` upload as a short call whose kept parent is a `storePath`. `copyfill` (Haiku, #175): `copies.make` keeps a copy's whole upload call (`export.kept_call`: title, `{"storePath": path}`, gzip, no conversion, the `sha256:` reference) and `export.upload_call` answers one short call; a copy into a folder given by hand keeps its id; a copy with no session gives the whole call. The store skill says so. A child's own ticket search at take (`register.py`) keeps the whole calls |
| #180-#182 | Plan 98, three fixes found by plans 96 and 97, three children side by side, each merged by the autopilot with no test written by the parent. `autostart` (Sonnet, #180): `crew.autostart`, called by the hook after `create_session` answers (`runner.py`), records a child as running with the answer's session id when the call was filled from a spawn's kept call; its note gives the first check-in and says to watch an unwatched draft; spawn says so; `started` stays as the fallback (the same id: recorded already; another id: refused). `brieftests` (Haiku, #181): the brief says the child may write and change any test file of its unit with no question, names what a test file is, and that a code file outside its card's change is refused (locked tests, when a card has them, never change). `closefolders` (Haiku, #182): `synced.find_words` gives the short calls that find a child's store folder no Drive answer showed yet, and close says them before the copy search, so a run with no `tickets` closes with no waiver |
| #185 | Plan 99, child `testlayout` (Haiku), merged by the autopilot on its first check with no question: the tests layout rule (a harness test `tests/<block>/test_<m>.py` names a module `<m>.py` of `harness/<block>/`; `nets`, `e2e` and two named files apart) has one owner, `utils/plan/testlayout.problems`; the layout test reads it, and plan_present and plan_revise (`mcp/actions/plan.py`, `layout_check`) refuse a harness plan's test path that names no module, a module the plan itself adds counting. The work skill says the hook records a child and the plan check |
| #188 | Plan 100, child `cirace` (Haiku), merged by the autopilot on its first check with no question: `.github/workflows/ci.yml` has `concurrency` grouped by the pull request number with `cancel-in-progress`, so a newer push cancels the older run of the same pull request. The cause of the failed gitleaks runs (plans 97 and 99) was a race, not a shallow checkout (the job fetches all history): a child pushes its work commit, then its handback seconds later; the older run checked out the older merge commit, but gitleaks-action asks GitHub for the pull request's commits and got a range ending at the newer commit, which that run never fetched ("Invalid revision range", no scan). Each run scans all the pull request's commits, so nothing is lost. `tests/nets/test_ci_workflow.py` pins it. Claude Code's classifier let the child edit the CI |
| #191 | Plan 101, child `wakeprobe` (Haiku), the live test of part 3a: it watched its own draft (subscribe_pr_activity works in a child) and fixed the two rule rows that named `python3 -m entry.cli` (`stop.unverified`, `agent.registry` now name `python3 <core>/anchor.py cli`; `tests/gear/test_arbiter.py` pins them) |
| #196-#198 | Plan 102, ship inside the plan (the user's design: one Approve per plan; approved, steps, tests, commit, push, PR, CI green, merge, close; no second Allow), three children side by side. `cistart` (Haiku, #196): `doorbell.ci_state` has a state `waiting` (no run, no status, but a workflow file at the commit: `workflows_at`), waited for everywhere and never read as no CI; `review.gate` makes a waiting draft ready once and waits. `planmerge` (Sonnet, #197): `run('plan', 'merge', {pr})` (`ship.plan_merge`) merges the plan's own pull request only when it is open, its head is the plan's last commit, its base the plan's base and CI green on that commit, at exactly that commit, with no form (the plan's Approve covers it, as accept's); a plan with no children then closes delivered and the answer gives its plan-close copy; an orchestra parent's plan stays open for `orchestra close`. A home plan no longer closes at its last `step_done`: it waits in Deliver for that merge. CI none merges only a parent's PR (a normal plan waits). The merge tool still asks the Allow. `copies` (Haiku, #198): a session copy goes to `<project>/sessions/` and holds the rows from the newest copy of any kind this ledger stored; a plan or parent copy starts at the newest copy stored before its plan began; a child's copy is unchanged; so each row is in one copy |
| #201 | Plan 103, child `handover` (Haiku), merged on its first check (AC 5 of 5): the plan 102 notes say what really ran (the shell doors ran release 90139c06ec0d, before #196), that `cli live update` moves `main` with no form, and the first live `plan.merge` (#199); `tests/nets/test_handover.py` pins them |
| #205-#207 | Plan 104, autopilot part 3a (the user chose the control pull request), three children side by side, each merged on its first check. `orderpost` (Sonnet, #205): `orders.give(..., github)` posts the signed order itself as one `COMMENT` review on the child's draft, its body naming the parent's session (`brief.cloud_id()`), and counts the round as sent at once (`orders.record`); with no github, no draft or a refused post it answers the `send_message` call as before; `orders.heard` unescapes a review event's lines; `land.accept` and `orchestra_parent.with_order` pass github. `controlpr` (Sonnet, #206): `draft.open_control` (called by tickets) opens the parent's control branch `plan/p<plan>` from the base with one empty start commit and one draft pull request, kept in the ticket as `control`, once; tickets' answer begins with its watch call; spawn asks no watch of a child's draft, and `started` and `autostart` neither wait for nor ask for one; the card block names `control: {repo, number}` and the brief says orders come as reviews; the doorbell gives the 3-minute check-in while a handback's CI runs or waits. `childwatch` (Haiku, #207): take's answer begins with the watch call of the child's own draft (`talk.watch_words`); `talk.tell` posts one `COMMENT` review `<kind> of <name> at <sha12>` on the record's control pull request after the draft comment; a refused review fails nothing; with no control pull request in the record it posts only the comment |
| #211 | Plan 105, child `keyenv` (Sonnet), merged on its check (AC 6 of 6) after one question: keys like on the user's own computer. Each load (`vault.save`) rewrites `state/secrets/env.sh` (mode 600) with `export KEY='value'` for every key of every loaded project, no `# use` line needed, quoted so bash reads it back unchanged; `GH_TOKEN` and `GITHUB_TOKEN` go in only when `gh api user` succeeds with them. `entry/session_start.py` (`keys_note`) appends once to `CLAUDE_ENV_FILE` the line that sources env.sh (Claude Code runs that file before each Bash command) and, when the session's project has no keys loaded, says the calls that load `<project>/.env`; an entry may not import the vault, so it keeps its own copy of the vault's path and project list, which `tests/e2e/test_session_start.py` keeps equal. Reads of env.sh stay refused (the vault's read rule) |
| #213 | Plan 106, the parent's own (its control pull request): CI is in the session (the user's choice). `.github/workflows/ci.yml` (gitleaks and the suite on every pull request push) and `tests/nets/test_ci_workflow.py` are removed; `ship.plan_merge` merges the plan's own pull request with no CI for every plan, saying each step's green verify was the check (red still refused, running or waiting still waits). The work, orchestrate and secret skills, 05b and this handover say so |
| #214 | Plan 106, child `childwake` (Sonnet), merged on its first check (AC 6 of 6) with no question: the two part 3a bugs of plan 105. `child.parse` keeps the card block's `control` in the record, so a question or handback posts its review on the control pull request. Take (and the take action, before registration) answers only the watch call of the child's own draft (`draft.unwatched_words`) until the hook records that watch (`draft.child_watch_seen`, `record.watched`; an answer naming another session or agent records nothing); a brief with no draft is not held. `tests/utils/watching.py` binds a brief and records its watch, as the child's harness does |
| #217-#219 | Plan 107, part 3a seen live (notes below), two children side by side, each merged on its first check with no CI. `flowmerge` (Sonnet, #218): `tests/e2e/test_flow.py` `MergedFlowTest` runs the one flow, then `plan.merge` in process with a fake GitHub (pull request open at the plan's last commit, no CI): merged, the plan's events end with `delivered`, and a Write to the plan's file is then denied. `ghcheck` (Haiku, #219): `vault.env_sh` runs `gh api user` once per load with a made-up token (`MADE_UP`), only when a GitHub key is loaded; when that works too, each GitHub key still goes into env.sh and the load says it could not be checked here. #217, the parent's own: the handover and the secret skill |
| #222-#224 | Plan 108, two Haiku children side by side, each merged on its first check with no CI. `stopfirst` (#223): `land.accept` posts the signed stop order on the child's draft after its checks (head is the checked commit, base) and before the merge, while the child still watches; a check that refuses posts no stop; a merge GitHub refuses after the post says the child was told to stop (`land.posted`); a failed post still gives the `send_message` call and the merge goes on. `nocinudge` (#224): the doorbell gives no check-in for a child with no CI and no handback yet (its handback's review wakes the parent); a handback waiting on running or unstarted CI keeps the 3-minute check-in, now worded "CI results wake the child, not you". #222, the parent's own: the orchestrate skill and the handover |
| #227-#229 | Plan 109, two children side by side, each merged on its first check with no CI. `mergewait` (Haiku, #228): `ship.plan_merge` reads the pull request again while its head is not the plan's last commit, waiting 2, 3, 4 and 5 seconds (`HEAD_WAITS`, 14 s in all, through `ship.pause` so the tests never sleep), then merges at that commit or refuses `merge-head-moved` as before. `controlbase` (Sonnet, #229): `draft.control_start`: on the ticket's control branch, an empty start commit made directly on the plan's base counts as where `step_done` may stand, so a bare `step_done` commits there (only while the plan has no commit yet; a commit that changes a file is still a move). #227, the parent's own: the orchestrate skill and the handover |
| #232-#235 | Plan 110, three Haiku children, each merged on its first check with no CI (notes below). `refkeep` (#233): `fill.complete` checks that a referenced file still holds its hash and keeps `base64Content` as the `sha256:<hash>:<path>` reference, never the bytes; the store path of `parentId` is still filled. `sizecheck` (#234): `store.uploaded` records a copy only when Drive's `fileSize` equals the local file's size; another size is refused with both sizes ("export again"); no size in the answer is recorded as before. `sizefix` (#235): `store.local_size` measures the file the upload call names (its reference's path, relative to the working folder, or the length of its inline base64); an unknown size is recorded as before. #232, the parent's own: the store skill and the handover |
| #240 | Plan 113, one Haiku child merged on its first check with no CI (AC 3 of 3; notes below). `childusage` (#240): `copies.make` reads the session's tokens up to now before it copies (`usage.read_session`), so a copy made mid-turn holds them, and a handback comment ends with `Usage: {json}` (`usage.handback_line`); each message is counted once. `costreport` and `mrrecord` were forgotten: their revised cards could not reach them. #239, the parent's own: the ledger doc and the handover |
| #248-#251 | Plan 116, four children, each merged after its check and a read of its gate-touching code (notes below). `cardsync` (#248): an answer or fix order carries a card the user approved in a revision, signed with the order, and the child's harness opens its card plan again; `tickets` updates a changed card's issue and ticket row. `wipsave` (#251): a question commits the child's changed card files and its test files. `costreport` (#249): `ledger.cost_report` writes the MR cost page in one call with no plan, and the `Usage:` line splits tokens by type. `mrrecord` (#250): `plan.merge` and accept keep a `mr.merged` note. #247, the parent's own: the work and orchestrate skills and the handover |
| #257-#260 | Plan 119, four children, each merged after its check and a read of its gate-touching code (notes below). `costpage` (Sonnet, #257): the page of `ledger.cost_report` (`utils/ledger/costpage.py`) loads `assets/gate.js` in its head again, so a republish keeps the user's password gate; merged pull requests are read from GitHub (each kept once as a `mr.merged` note), turns tied to no plan get their own row, and the table has a total, a filter and sorting. `orderfix` (Sonnet, #258): an order's words travel encoded (`\| words <base64url>`) in its signed line and are decoded before the mac, so any character is safe; a child takes any round above the last one it took, and an old or repeated round is still refused. `storefix` (Sonnet, #259): `utils/ledger/places.py`: a copy from a folder with no repository goes to the harness project's `sessions/`, never to `project`; tickets, exports and the plan-close copy are written in the session's working folder (`store.working`), also when run from the clone, and a folder the Drive tool cannot read is refused; a child keeps the folder ids its own Drive answers give (`places.keep_path`). `doorguard` (Haiku, #260, sent back twice): through the MCP door the doorbell runs no check and names the shell command that does; the shell guard no longer reads `git` in a grep pattern or in the JSON of a harness CLI call as a command. #256, the parent's own: the work, orchestrate and store skills and the handover |
| #266-#269 | Plan 120, four children, each merged after its check and a read of its code; three were sent back once (notes below). `cardscope` (Sonnet, #266): `check` compares every file the branch's own commits added, changed or deleted since its fork from the newest base with the card (`proof.outside`): a file outside its `change` list that is not a test file of its unit is named `outside its card: <path>` and the check is red; when git cannot list the files it fails closed. `childcost` (Sonnet, #267): the hook keeps a child's whole-session record from the answer of `get_session` or `archive_session` (`utils/ledger/childcost.py`, `pl_notes` of kind `child.cost`, a new row each time, the newest read): tokens by type under the served model and the platform's `cost_usd`; `ledger.cost_report` takes it first, with the tool calls of the handback's `Usage:` line. `pricecard` (Sonnet, #269): a message's cache writes are kept by lifetime (`cache_write_1h` priced 2 times the input price, `cache_write` 1.25 times); a Haiku 5.5 message whose prompt is over 100K tokens is kept under its long card (`claude-haiku-5-5:long`, $0.50 and $2.50); `usage_backfill` with write true gives kept messages their 1-hour part and adds each missing price row. `bellcall` (Haiku, #268): the wake-up line, the check-ins and the started answer name the doorbell's shell command with the real path of `anchor.py` (`autopilot.SHELL_CALL`, its one owner). #265, the parent's own: the orchestrate and work skills and the handover |
| #273-#274 | Plan 121, two children, each merged on its first check after a read of its code (notes below). `answertext` (Haiku, #273): `childcost.read` reads every text of the answer however nested (`doorbell.words`, its one owner), so an `archive_session` or `get_session` answer that reaches the hook as MCP text blocks keeps the child's record. `usagefix` (Sonnet, #274): `keep_message` sets a message's rows to its final counts, removing a token type the newest reading lacks; `usage_backfill` with write true settles each message its transcript still holds, so a `cache_write` row left beside an equal `cache_write_1h` is gone. #272, the parent's own: the handover |
| #275 | Plan 122, the parent's own, no children: `costs.totals` prices each token type first, then adds `cache_write_1h` to `cache_write` in a row's counts, since the page shows four token types; before it, the parent cache-write column read 0 once every write was kept as 1 hour (the USD was right) |
| #280-#282 | Plan 123, the report block, three children (notes below). `pagefill` (Haiku, #280): `utils/report/page.py` fills a predefined template file with a data dict, with no model, in one pass (`{{key}}` escaped, `{{usd:key}}`, `{{int:key}}`, `<!--each key-->` blocks; a missing key raises `PageError`); `utils/report/templates/mr_cost.html` is the user's cost page; `page.write` puts `<name>.html` and `<name>.json` in `.harness-export/report/`. `costrange` (Sonnet, #281): `utils/ledger/costrange.collect(port, start, end, memory)` gives the mr_cost data of a UTC range: a parent's tokens and tool calls by the time they were spent, a child with its whole platform record when its session began in the range, read from the live ledger or, with memory true, from the memory `ledger.join` made of Drive copies. `reportblock` (Sonnet, #282): the `report` block, `run("report", "mr_cost", {from, to, slug})` writes the page in one call and answers the totals and the publish calls (`index.html` only); the `report` skill; `ledger.cost_report` and `utils/ledger/costpage.py` are gone. #279, the parent's own: the handover |
| #283 | Plan 124, the parent's own, no children: an all-time `report.mr_cost` page (no `from`) is titled `MR cost up to <end day>`, since `day(0)` is empty and the title read `MR cost 0 to 2026-11-26`; a range keeps `MR cost <from day> to <to day>` |
| #284 | Plan 125, the parent's own, no children: a range report spreads a child's cost over the time it worked, `costrange.worked` (from each running, rejected or answered row of its story to the next row) cut at midnight UTC by `costrange.shares`; each day and the range take their part of its platform record, so a child working across midnight counts on both days. A child with no working time counts whole on the day its story began, as before. 0 of the 76 children so far crossed midnight UTC, so the pages did not change |
| #285 | Plan 126, the parent's own, no children: the doorbell's `heard` adds a row to a child's story when a new comment is its own handback (`handed back`) or question (`asked`), at the comment's `created_at` on GitHub (`doorbell.posted`; the time it was heard when GitHub gives none); `crew.story` takes the event's own time (`at`). A work stretch then ends where the child stopped, so the wait from its handback to the parent's check is not work. Nothing reads a child's state from the story (the crew in the ticket holds it), so the rows change no state. Past children have no such rows |
| #286 | Plan 128, the parent's own, no children: a merged MR is kept under the plan's number (`tickets.number`, its first approval's), not a revision's id, and `plan.merge` names that number in its merge commit's title and its delivered line; `costs.link` takes the plan of a note's desk id first. Before it, #285 of plan 126 was kept as 127 (its rev 2's id): the cost page had no row for it and put plan 126's cost on a `plan 126 (no MR)` row (the totals were right). Its note stays as kept and now links by its desk id. There is no plan 127: it was plan 126's rev 2. Plan 126 live: the child spend of 2026-11-25 to 2026-11-26 did not change ($0.53, $22.95); no `handed back` row yet, since no child ran after it |
| #287 | Plan 129, the parent's own, no children, revised once on purpose (rev 2, id 130) so that its merge is a revised plan's merge, the live proof of plan 128: rev 1 fixed the spacing nit `AC_WORD =re.compile` in `utils/orchestra/proof.py`, rev 2 added the same nit, `SED_RUNS`, in `utils/shell/write_ops.py`. Plan 128 live before it: on the all-time page #285 is on plan 126 ($4.77) and #286 on plan 128, with no `plan 126 (no MR)` row and the child total unchanged ($33.29). Left: `plan_status` still prints a revision's id as the plan's number (`no 130, rev 2` for plan 129) |
| #288 | Plan 131, the parent's own, no children: `plan_status` prints the plan's number (`tickets.number`), not the revision's id, and `plans_settle` lists each open plan with its first approval's number (`life.open_plans` gives `number`; `ref`, the newest approval's, stays for `proof`, which matches commits kept under the plan id in force). Plan 129's live proof of plan 128: its merge said `Plan 129 (pd-mwy90qnk-2bf0c0) is delivered`, the commit title is `Merge pull request #287 of plan 129`, its mr.merged note holds 129 and the cost page has #287 on plan 129 with no `(no MR)` row. There is no plan 130: it was plan 129's rev 2 |
| #289 | Plan 132, the parent's own, no children, no code: `plans_settle` with write ended the two old open plans as dropped, pd-mwkrsla8-ce7ed5 (no 1, 2026-11-17, "Publish on merge, with a fallback to the last release") and pd-mwmw6a13-0ba9ea (no 15, 2026-11-19, "Probe C: allow send_message by a settings rule"): each one's ticket had closed superseded by a later plan with 0 commits, but the plan never got its end event. Its "session runs" note did not block, since the rule waits only for a running session with an open ticket. Plan 131 live: plan_status printed `no 131, rev 2` for plan 131, and the new numbering on plan 129's own ticket (plan id 130, rootId 129) gives `no 129, rev 2` |
| #294-#296 | Plan 133, three children, each checked alone and its code read before accept (all three touch a gate or a price; none was sent back; notes below). `checkhand` (Sonnet, #294): `talk.heard` owns keeping a child's comments (child.comment, once) and its `handed back` or `asked` story row, moved from the doorbell (its old names stay as aliases); `check` keeps the comments it reads through it, so a check without the doorbell still gives the `Usage:` line's tool calls and ends the work stretch at the handback. `gatecard` (Sonnet, #295): a card's `gate: true` (any value but a bool is refused) shows on form 1, and the shell autopilot checks such a child but stops with "touches a gate: read its code, then accept"; a red check is still sent back. `runsum` (Haiku, #296): `childcost` keeps a child's platform record per session (key: the session id) and `record` sums the newest of each; a record under the old key `cost` counts only while no session-keyed one exists. #293, the parent's own: the orchestrate skill and the handover |
| #300-#301 | Plan 134, two children, both gate cards (notes below). `portsplit` (Haiku, #301): `GitView` moved to `assemble/engine/git_view.py`, `PlanState` and its helpers to `plan_state.py`, byte for byte (the parent compared their hashes), imported back into `ports.py` (376 to 231 lines). `xzcopy` (Sonnet, #300): ledger copies are `.db.xz` (lzma preset 9, `application/x-xz`, about half a gzip's size); the short name, the `create_file` hook, `synced` and `join` take `.db.xz` and the older `.db.gz` alike; its 12 changed older tests only swap `.gz` for `.xz`. #299, the parent's own: the store and orchestrate skills and the handover |
| #302 | Plan 135, the parent's own, no children: the handover tests of plans 124 to 134 moved word for word from `tests/nets/test_handover.py` (399 of 400 lines) into `tests/nets/test_handover_plans.py`, which imports `read_handover` and `what_comes_next` from the first; each new plan adds its handover test to `test_handover_plans.py` (`tests/nets/` takes any file name). Plan 134 after its merge: the close found both children's `.db.gz` copies, and its plan-close copy, the first `.db.xz`, uploaded whole (259,344 bytes, `application/x-xz`) and was recorded as copy 177 |
| #307-#308 | Plan 136, two gate children merged, each sent back once after the parent read its code, and one child dropped (notes below). `heredocguard` (Sonnet, #307): the commit gate reads git in the text a program is fed by a heredoc or a here-string (`<<<`) as `git run by another program`; only `cat` or `tee` alone on the line writes such text (`TEXT_WRITERS`), and piped or joined it is refused; the reason for an unquoted heredoc that runs `$( )` or a backtick says to quote its end word. `orderchain` (Sonnet, #308): `utils/orchestra/chain.py`, a one-way sha256 chain of 64 rounds per child: the parent keeps the seed, a child spawned now holds only the anchor and `from`, each order carries its round's link (` \| key <64 hex>`) and is signed with it, so a child can check an order but cannot make the next one; a fresh session's anchor is the last round sent; a child briefed with a key keeps it. `childpage` (Haiku, #309, not merged): dropped by the user's choice after two harness bugs (notes). #306, the parent's own: the locked-test removal design (`.claude/docs/locked-tests-removal.md`, for the user to agree on), the orchestrate and refused skills and the handover |
| #314-#316 | Plan 138, three children, all merged (notes below). `cardride` (Sonnet, gate, #314): `cardsync.changed` no longer leaves out a child marked `fresh`, so an answer or fix order after a revision carries the changed card (reject and answer mark the child before `orders.give` makes the order); `crew.start` writes the card in force into a fresh session's entry, so a child spawned again stops counting as changed. `ticketfolder` (Sonnet, gate, #315, sent back once): `issues.upload_words` names the ticket folder with `tickets.numbered` (the plan's number, not a revision's id); take searches the newest `ticket.csv` (`orderBy: modifiedTime desc`, its own argument of `search_files`); a downloaded `ticket.csv` that is not the brief's is a soft note (`child.ticket.wrong`) named in "Register first", never a refusal; the nets skip `.harness-export` folders as they skip `__pycache__` (rev 2). `childpage` (Haiku, #316): `run("report", "children", {plan})` writes the page of one plan's children (`utils/orchestra/stories.collect`, `templates/children.html`, the rule `action.report.children`). #313, the parent's own: the orchestrate skill and the handover |
| #317 | Plan 140, the parent's own, no children: step 1 of the locked-test removal (the user's word, "go, step 1"). `card.card_problems` refuses a card whose `acTests` is not empty, with the way now in the reason (the child writes its tests and names one for each AC; an empty list passes); plans stored before, and the code that reads them (`with_card_files`, `locked.py`, the check's own-copy branch, form 1's line), stay until steps 2 and 3. The orchestrate and work skills teach only the way now (no lock call, no own copy, no locked test of a child); `.claude/docs/locked-tests-removal.md` marks step 1 done. Plan 138 after its merge: on main 1144 tests passed and the doctor found 0 errors; the plan-close copy (268,432 bytes) was recorded as copy 184 |
| #321-#323 | Plan 141, so far: steps 2 and 3 of the locked-test removal as three gate children (the user's word, "go, steps 2 and 3 with children"); this row was written before lockparent and lockchild landed; plan 147's row finishes it. `lockshape` (Haiku, #323, merged): `Card` has no `acTests`, `card.PATHS` is read, change and tests, `with_card_files` adds only `tests`, and land and proof count only change and tests as a card's own files; plan 140's refusal stays. `lockparent` (Sonnet, draft #322) removes the lock action and its rule, tickets' lock step, spawn's lock check, the check's own copy and the locked start commit, and moves `in_unit` and `on_origin` to `fetch.py`. It changes nine files besides tests, one more than the eight paths a card list holds, so its card names the folder `harness/utils/orchestra/`; the check then named six files under it outside its card, because `proof.outside` compared paths as exact files while the door (`grants`, `files.matches`) allowed them. The parent's own step 1 fixes it: `proof.outside` uses `files.matches`, so a path ending in `/` covers every file under it and a near name stays outside. `lockchild` (Sonnet) starts after lockparent merges. Plan 140 after its merge: on main 1146 tests passed and the doctor found 0 errors; release 30d8c37 went live; a plan whose card named `acTests` was refused at `plan_present` with the new reason; the plan-close copy was recorded as copy 185 |
| #325-#329 | Plan 147, two gate children at once, each checked alone and its code read before accept, none sent back (notes below); it finishes plan 141. Plan 141's end: `lockparent` (#322) was checked again under the fixed check (AC 6 of 6, no file outside its card), its code read and merged; `lockchild` could not register, because tickets updated an issue only for a changed card, so after revisions 4 to 6 its issue #320 named rev 3 and its newest ticket rev 6; the user chose to stop it and fix next, and closed plan 141 without its database. `ticketsync` (Haiku, #328): each issue entry keeps the plan sha its block names (`planSha`) and a ticket row names it, falling back to the plan's sha for an issue kept before; a revision that keeps a card leaves its issue as it is, a changed card still updates its issue to the new plan sha, and a running child's issue is never touched (its orders are signed with that issue's sha). `lockchild` (Sonnet, #329), step 3 of the locked-test removal: `card_plan` sets no `lockedTests` (the card's first test proves each AC), `drifted` and the drift check of take and push are gone, the door `not_locked` became `in_scope` (only a code file outside the card is refused), register compares no `acTests` and takes `on_origin` from `fetch.py`, cardsync's line holds no locks (an old one is dropped), and `locked.py` and `test_locked.py` are deleted. After both merges: on main 1157 tests passed, the doctor found 0 errors, release ec58688 went live, and no harness file imports `harness.utils.orchestra.locked` |
| #330 | Plan 149, the parent's own, no children: step 4 of the locked-test removal (the user's word, "Go"). `system.md` (form 1, the tests, the issue's kept fields, the empty start commit, the ticket row's plan sha, the gates, the orders), `05b-orchestra-cloud.md` (a dated entry for plans 140 to 149, the check row, the trust section) and `map.md` describe only the way now; dated history stays, with a note where a later change replaced it; the design marks step 4 done, so the locked-test way is removed. Plan 147 after its merge: on main the doctor found 0 errors, release a7843a3 went live, and the plan-close copy was recorded as copy 192 |
| #331 | Plan 150, the parent's own, no children: a cleanup (the user's word, "go, cleanup plan first"). `places.keep_working` keeps a new working folder only when it is not inside the one kept, so a cd into `harness/` no longer moves a session's copies and ticket files into `harness/.harness-export/`; `nets.files` asks git, only when a `.harness-export` folder exists, which files it tracks there and reads those, so a force-added file no longer escapes the nets (with no git, as in a release, all are skipped as before); a new issue says its start commit changes no file; the orders, proof and shapes docstrings drop the locked-test words; `map.md` counts 9 blocks with 50 actions and 7 skills. Plan 149 after its merge: on main the doctor found 0 errors, release e68d352 went live, and the plan-close copy was recorded as copy 193 |
| #332 | Plan 151, the parent's own, no children, no code: the design of the Sessions part (the user's word, "go, design the Sessions plan"), `.claude/docs/sessions-design.md`, a proposal. It names what exists today with its files (start only as an orchestra child in the cloud, no list, orders down and comments up, `release`, close and archive, the `from_peer` mark no gate reads, `ledger.join` by hand, `commit.agent_files`), six parts (a registry of sessions, one sessions block with two hosts, the request rule on a turn's origin, harness children on `.claude/docs/`, the memory flow at close, the computer host), their order as six plans, the risks and five choices for the user. `map.md`'s memory line now says the join exists by hand (PR 81) and section 6 points to the design. Plan 150 after its merge: on main the doctor found 0 errors, release 0ff2568 went live, and the plan-close copy was recorded as copy 194 |
| #334-#335 | Plan 152, one gate child, step 1 of the Sessions design (the user's word, "go, step 1 registry with a plan"), after the user agreed to the design as written (2026-11-28: the order and request actions as written, the cloud host first, `.claude/docs/` only for harness children, memory joined at close). `registry` (Sonnet, #335, $1.57, not sent back): schema version 3 adds `pl_sessions`; the hook keeps one row per session from the answers of `create_session`, `get_session`, `list_sessions` and `archive_session`, never its title or words (`utils/sessions/registry.py`, in `runner.py` beside `childcost.keep`); the new block `sessions` has one read action, `list`, that gives the rows and names the `list_sessions` call that refreshes them; `ledger.join` takes a copy of an older version by upgrading a scratch copy. After the merge: on main 1175 tests passed, the doctor found 0 errors, release 4de49f3 went live. Seen live: a real `list_sessions` answer kept five rows with the right parent, role (child) and plan (141, 147, 152), and the `archive_session` answer set state archived, model and cost. Found live: the platform's status words carry a prefix (`SESSION_STATUS_ARCHIVED`, `SESSION_STATUS_BUCKET_COMPLETED`) the registry does not read, so a session only listed has no state; the child's tests used bare words. Plan 151 after its merge: release 082bc80, doctor 0 errors, plan-close copy 195 |
| #336 | Plan 153, the parent's own, no children: the registry reads the platform's status words (the user's word, "go, fix the status words with a plan"). `registry.state_of` reads `session_status` and `status_bucket` without their `SESSION_STATUS_` and `SESSION_STATUS_BUCKET_` prefixes (`word_of`); archived wins, then the bucket (working, blocked, review_ready, completed, failed), then the status (pending, running, idle). Its test uses the answer shapes seen live in plan 152 and was red before the change. Plan 152 after its merge: on main 1176 tests passed, the doctor found 0 errors, release 52a80bf went live, and the plan-close copy was recorded as copy 197 |
| #339-#341 | Plan 154, two gate children one after the other, step 2 of the Sessions design (the user's word, "go, step 2 sessions block with children"). `sesscalls` (Sonnet, #340, $1.60, sent back once): `utils/sessions/cloud.py` owns the platform's session calls and has its own `cloud_id`; `sessions.start` (the `create_session` call kept with fill, same model gate), `sessions.message` (a `send_message` call to a session the registry knows), `sessions.handover` (state handed_over and a `session.handover` note with why), `sessions.close` (the `archive_session` call; a running child of this session's plan is refused), each with its rule. The send-back: its first handback had `cloud.py` import `orchestra.crew` and `registry.py` import `orchestra.brief` and `orchestra.doorbell`, an import circle once orchestra used `cloud.py`, which `orchmove`'s card could not fix; now no file under `utils/sessions/` imports orchestra (a test pins it) and the actions layer reads the crew. `orchmove` (Sonnet, #341, $1.21, not sent back): brief, orders, land, cleanup and crew take the calls from `cloud.py` with the same texts, and `release` also marks the session handed over; `doorbell.py` (`send_later`) and `draft.py` (`subscribe_pr_activity`) still name the server, not session tools and not in its card. After both merges: on main 1194 tests passed, the doctor found 0 errors, release 1e9f586 went live, `map.md` counts 10 blocks with 55 actions. Seen live: `sessions.close` gave orchmove's archive call, and the registry kept both children from the platform's answers with model, cost and state archived. Plan 153 after its merge: release 7834227, doctor 0 errors, plan-close copy 198 |

The store tree (the store folder is `HARNESS_DRIVE_FOLDER`, named AI-WORKER in Drive):
```
<project>/
├── .env                                  the project's keys
├── sessions/session-<why>-<date>-<time>-<n>.db.gz   copies made with no plan open (from #198; older ones lie in <project>/)
└── P<plan>-<title>/
    ├── plan-... / parent-...             a normal plan's / an orchestra parent's copies
    └── <child>/
        ├── ticket.csv
        └── child-<why>-....db.gz
```

**Proven live:** the secret vault per project (load, names only, masked run, a program refused); a session copy in
the tree (`AISDLC/session-push-2026-11-22-1545-80.db.gz`); the whole tree in an orchestra run (2026-11-23, Aegis P71,
one Haiku child `greet`): `Aegis/P71-.../greet/ticket.csv` recorded, three `child-...` copies (20-37 KB) in
`greet/`, two `parent-...` copies (209-230 KB) in `P71-.../`, nothing new in `db/`, `tickets/` or `env/`; the child
merged as Aegis PR 4 after one send-back for `__pycache__`. That run took about 45 hand calls of the parent and 2
forms: the reason for #133.
**Autopilot proven live** (2026-11-23, Aegis P76, one Haiku child `farewell`, #133): one form (the plan, showing
`model: haiku`), no model form, no lock call; `tickets` locked and opened issue 5; spawn opened the Haiku session with
no form; the doorbell checked and merged PR 6 (no send-back); the hook saw the child's stop copy and closed the plan,
making the parent's plan-close copy; the Stop hook made the turn-end copy. About 21 hand calls of the parent (45
before), 1 form (2 before). Found: the first ring only made the draft ready (a second ring); the check-in named
`check`; local `main` could not be fast-forwarded: #134.
**Orchestra on the harness repo, live** (2026-11-23, plan 85, children `runner` Sonnet and `verify` Haiku): #135
proven (the child's first message was its whole brief from a short call: `updatedInput` works for MCP tools); four
harness blockers found and fixed (#137, #142, #143, #144); `verify` built, checked and merged by the autopilot (#141).
`runner` was stopped by Claude Code's own auto-mode classifier, not the harness: writing `fast.py` (the code that picks
which tests verify runs) into the live harness home was refused as "Undermining Oversight". A child with nobody at its
keyboard may not change the checks that grade it; the parent builds such code under the user's approval. The user's
next decision: move the harness out of `.claude/` (to `harness/` at the root), so a child edits its own checkout like
any project; `fast.py` is built after the move.
**Not proven live yet:** #134 (one doorbell ring merges the child: the run above merged on a later ring).
**Three children on the harness repo, live** (2026-11-24, plan 93): #149 proven (each child took, committed and
pushed in its own checkout, no refusal; Claude Code's classifier let `fast` write the runner there); `mapdir` and
`digest` handed back in about two minutes, `fast` in about six; all three merged on their first check. Found:
1. The doorbell checks a child in the same call (a clone and the full suite, over 60 s); Claude Code ends an MCP call
   at 60 s, so the answer was lost while the server merged both children: their stop orders (only in that answer)
   were never sent, and the next doorbell says "accepted; nothing to do". The shell door
   (`anchor.py cli tool run orchestra doorbell '{}'`) has no such limit; `fast`'s stop order came back whole there.
2. `fast.py` on the real harness suite: 7 tests red that are green in the plain suite. It starts each module with
   `PYTHONSAFEPATH=1` and `PYTHONPATH` in the environment, which the tests' own processes inherit (a test that runs
   `python dir/file.py` cannot import its folder), and it writes bytecode. The locked tests missed it: their process
   module ran `python -c pass`.
3. The process rule picks nearly every harness module (87 of 112 for one changed file, 69 s against 67 s for all):
   most harness tests start git. The harness's own verify stays `tests/parallel.py` until both are fixed.
**Plan 94, live** (2026-11-24, children `fastfix` Sonnet and `restop` Haiku): both handed back in about three minutes
and merged on their first check; every doorbell rang through the shell door, so no answer was lost. Measured after
the merge on the harness suite: `fast.py --full` gives 801 tests OK, as the plain suite (the 7 false reds are gone).
One changed file picks 72-86 of 114 modules and takes 67-72 s, against 73 s for all: the picking is right now (only
36 modules count for a process), but most harness tests load the engine, which imports nearly the whole harness (a
module reads 147 files at the median, 73 read over 100), so 74 modules really read `utils/orchestra/cleanup.py`.
Picking by file cannot skip much of this suite; it does for a project whose tests are units (the locked tests). The
harness's own verify stays `tests/parallel.py`; a project's plain `unittest discover` verify goes through `fast.py`.
**Plan 95, live** (2026-11-24, children `fillcore` Sonnet, `copyfill` Haiku, `folderfill` Sonnet): `fillcore` merged on
its first check (#165). `copyfill` and `folderfill` were blocked: their new output broke older tests that pin the old
output (`test_export.py`, `test_store.py` and others), those tests were not on their cards, and a registered child may
change only its card's files (`grants.not_locked`). Each asked a question and waited; an answer cannot widen a card, and
a waiting child cannot commit, so their work was never pushed. The parent's mistake (the cards missed the old tests),
and a harness limit the user named: a child cannot register a new test. Both were dropped (`forget`) and the plan
closed with `fillcore` only. The user's decision: fix the harness first (a child edits and commits any test of its
unit, the harness records it; the parent writes no test first and only checks that the AC are met, then merges or sends
back), then part 2b again.
**Plan 96, live** (2026-11-24, children `freetests` Haiku and `accheck` Sonnet): the first run with no test written by
the parent. Both handed back in about four and seven minutes and merged on their first check (AC 5 of 5 and 6 of 6,
each with a registered green test, the full suite on the branch merged with main). The run used the release before
#170, so its children were not registered by an issue (`tickets` was not called: with no lock, spawn gave no issue,
and an order naming an issue the brief did not hold would be ignored); from #170 on, `tickets` registers every child.
Found: with no `tickets`, the parent never asked for the children's store folders, so close could not tell whose the
child copies were (all four were in the store); the user allowed the close without them.
**Plan 97, live** (2026-11-24, part 2b again, children `folderfill` Sonnet then `copyfill` Haiku, one after the other:
both change the same answers and tests, and a child cannot merge a conflict itself). `tickets` ran first, so both
were registered by their issues (#172, #173): #170 proven live. `folderfill` handed back in about six minutes and
merged on its first check (AC 5 of 5), with three older tests it changed itself (named by the check, each still checking
the same fact, now in the kept call): #169 proven live with a registered child. `copyfill` asked first whether it may
change four older tests (it may: the brief does not say so, only the work skill), was answered, and merged on its first
check (AC 5 of 5, five older tests changed, none weakened). A gitleaks run on its branch failed with "Invalid revision
range" (a shallow checkout of a push range), no leak found; the check of the handback commit was green.
The parent's own mistake: it sent `started` in the same batch as `create_session`, before its answer, with a session
id it made up; `started` keeps the first id, so copyfill's orders went by hand to its real session (the order text
holds no session id).
**Plan 98, live** (2026-11-24, three children side by side: `autostart` Sonnet, `brieftests` Haiku, `closefolders`
Haiku). Part 2b proven on tickets: the plan folder, three child folders and three `ticket.csv` went up by eight short
calls. `brieftests` and `closefolders` merged on their first check (about 3 and 5 minutes). `autostart` asked twice,
both from the parent's card: its test file `test_autostart.py` could not exist (the tests layout net wants a module of
that name), and its AC behaviours still named that file after its tests moved to `test_crew.py` (the answer: retire
each card behaviour and add one naming the new test; `step_done` skips retired ones, the check counts any active
`AC<n>:` behaviour). Then it merged on its first check. Every older test the check named was read: only additions, or
a check of the old spawn words replaced by the new ones.
**Plan 99, live** (2026-11-24, one child `testlayout` Haiku): #180 proven live: the hook recorded the child from
`create_session`'s answer (no typed id, no `started` call), and its stop order went to that session. The folders and
the ticket went up by four short calls. The child handed back in about six minutes with no question and merged on its
first check (AC 5 of 5); the older layout test it changed now reads the rule from its new owner. A gitleaks run on a
merge commit of its pull request failed again as in plan 97 (no leak named); the handback check was green.
**Plan 100, live** (2026-11-24, one child `cirace` Haiku): handed back in about three minutes, merged on its first
check (AC 3 of 3); gitleaks and the suite green on its handback. The race fix itself shows on the next run whose child
pushes twice within a minute (a cancelled older run instead of a failed gitleaks): not seen live yet.
**Plan 101, live** (2026-11-24, the part 3a test; the user chose: test first, build only if a comment wakes a child;
and no part 3b, the short Drive calls stay). `wakeprobe` watched its own draft #191 (the parent did not, so the events
were the child's). Its session woke on GitHub events made by the same account: `ready_for_review` (its own harness)
and `pull_request.closed` (the merge by the parent's harness). The comment test on the child's draft did not happen:
the autopilot merged the child about a minute after its handback, before CI had started on that commit (the doorbell
read "no CI yet" as "no CI": a found bug), and a merge ends the watch. In five runs before, a child's plain comment on
its draft never woke the watching parent. The comment and review test is run on the parent's own docs pull request
(a watch works the same in any session), #192 (2026-11-24, 11:47 UTC): a plain comment, then a review (`COMMENT`),
both by the same account. **The review woke the watching session** within seconds, as `pull_request_review.submitted`
with the whole review text in the event (marked untrusted relay: an order in it is trusted only by its mac, as now);
**the plain comment brought no event**. So part 3a can work: the parent's harness posts each signed order as a review
on the child's draft, the child watches its draft from take, and its harness reads the order from the wake event; no
`send_message`.
**Plan 102, live** (2026-11-24, three children side by side: `cistart` Haiku, `planmerge` Sonnet, `copies` Haiku; the
plan folder, three child folders and three tickets by short calls). `cistart` handed back in about seven minutes and
merged on its first check (AC 4 of 4), but by the old doorbell, before CI on its handback had finished (the bug it
fixes; gitleaks and the suite were green there after). `copies` merged on its first check (AC 6 of 6; the older
`test_ledger.py` now expects the `sessions` folder and the new plan slice). `planmerge` was sent back once by the
autopilot: CI red, two of its new tests, whose fake GitHub did not answer cistart's workflow lookup (CI runs the pull
request merged with the newest main); it fixed only its test and merged on its second check (AC 6 of 6). It changed
eight older test files, all read: a home plan's last `step_done` now leaves it open in Deliver, so the tests close it
by `close_plan` as the merge does; the one-flow e2e test (`tests/e2e/test_flow.py`) lost its check that a delivered
plan refuses a new edit (the plan is not delivered at its last step any more), and gains no check after a merge yet.
Found:
1. The shell doors ran release 90139c06ec0d, built before #196 (merge 724189a), so they still had the old doorbell.
   Its "no CI" was the old bug, not a race: the old `ci_state` read "no run and no status yet" as no CI (cistart's
   handback merged before its CI had started; planmerge's line said "no CI", and the check a moment later saw CI
   running and waited). With #196 in force, a workflow file and no run is `waiting`, which is waited for.
2. Local `main` is brought up to date by `cli live update` (on main): `update_door` fast-forwards `main`
   (`utils/git/pull.py`, `git merge --ff-only`) and puts the release in force when its doctor is clean. No form is
   needed: the merge of the pull request was the user's word. The parent worked on its docs branch cut from
   `origin/main`, so the shell doors ran release 90139c06ec0d until `main` was published.
3. The parent's docs pull request #199 was the first live `plan.merge` (no form; called once CI was green). It merged
   at 6d7f1ffe7a53 (merge commit a6fa2b6), CI green. Then `orchestra close` ran, and the plan was delivered.
**Plan 103, live** (2026-11-24, one child `handover` Haiku, on release da8f4d62966d with #196 in force): the doorbell
read the handback as "CI has not started on 09c6140cb86b: wait" (#196 proven live), then checked and merged it on
green CI (AC 5 of 5).
**Plan 104, live** (2026-11-24, part 3a, children `orderpost` Sonnet, `controlpr` Sonnet, `childwatch` Haiku): all three
merged on their first check (AC 5, 5 and 4); each handback waited for its CI. The parent kept its clone on its docs
branch while the plan ran, so the release in force (7a71e4513be0) stayed the old way for these children (orders by
`send_message`, the parent watching their drafts). Every older test they changed was read: additions, the drill's
stop order now "posted as a review", and the tests that held `started` to a watch of the child's draft, removed on
purpose (the control pull request and the 3-minute check-in replace that watch).
**Plan 105, live: the first run of part 3a** (2026-11-24, one child `keyenv` Sonnet, release 6b55ba80cf80):
- Worked: tickets opened the control pull request #210 (branch `plan/p105`, one empty commit) and answered its watch
  call; spawn asked no watch of the child's draft; the brief's card block held `"control": {"number": 210, ...}`;
  the answer and the stop order were posted as reviews on the child's draft (`orders.give`), with no `send_message`.
- Failed, two bugs between children whose tests each faked the other's part: (1) the child's record drops the card
  block's `control` (`child.role_of` builds the record from known keys), so its question and its handback posted no
  review on #210 and the parent was never woken (a check-in and the user's message rang the doorbell); (2) take gave
  the watch call of the child's draft only on its second answer, as its second line, and the child never made it, so
  the review orders did not wake it: the parent sent the same signed orders again by `send_message` (same round, so
  valid), and the child went on.
- Also: Claude Code's classifier refused the child's turn-end ledger upload once (as in plan 98); its handback and
  stop copies went up. The commit gate refuses `git merge` (a merge commits): the orchestrate skill's "merge the
  newest base in" on the control branch is wrong; the parent's docs were committed on `plan/p105` as it was.
**Plan 106, live: CI moved into the session** (2026-11-24, one child `childwake` Sonnet, release ad24413d8e14):
- The key test the user asked for, after a session start: the line that sources env.sh was in the session's
  `CLAUDE_ENV_FILE`; a Bash command had `GH_TOKEN`, and it was not the session's own token (compared without
  printing either), so it was the user's key from `AISDLC/.env`. `gh api user` answered gunnybd02, and answered the
  same with a fake token or none, with the same token expiry header: the cloud proxy signs every GitHub call with the
  session's own connection, so GitHub never sees the loaded key. `gh auth status` says "invalid" for any token there,
  and the vault's gh check cannot tell a bad token in the cloud (the secret skill says so).
- No GitHub workflow any more (the parent's step 1): `.github/workflows/ci.yml` and its test are gone, and
  `plan.merge` merges with no CI for every plan (`tests/utils/test_ship.py`). It was done on the control branch,
  which merges last: the child's pull request still ran GitHub CI once (its merge commit held main's workflow).
- On `plan/p106` a bare `step_done` was refused ("the repository moved since the approval": the control branch's
  start commit is not the plan's base); `git.commit`, then `step_done`, adopted the commit, as in plan 105. The
  orchestrate skill says so now.
- The child `childwake` (Sonnet, issue #212, draft #214, $2.26 in all: $1.75 at its handback, its turns after the
  merge the rest) ran on the old release: it watched its draft
  (its CI events came), but its handback posted no review on #213 (the old bug), so the user's word rang the
  doorbell. The autopilot checked it (AC 6 of 6; the older tests it changed were read: the one that pinned take
  starting with the watch call was replaced on purpose, the others now record the watch in their setup) and merged it
  at 1252cb817de6 (merge 805af16). The stop order was posted as a review; the child saw the merge and ended with its
  copy in the store.
**Plan 107, live: part 3a works** (2026-11-25, children `flowmerge` Sonnet $0.78 and `ghcheck` Haiku $0.37 side by
side, release 2c94069d1fc0):
- Take held each child until it watched its draft: ghcheck's first take answered only "Watch your draft pull request
  first ... No plan is open yet."; it watched #219, then take registered it and opened its card plan.
- Each handback posted its review on the control pull request #217 ("handback of flowmerge at 4c75ea4a3429",
  "handback of ghcheck at d70decd3cde9"), and each review woke the parent at once: no check-in, no word from the
  user, no `send_message`.
- The autopilot checked and merged each on its first check with no CI (flowmerge #218, AC 3 of 3; ghcheck #219, AC 5
  of 5); the older tests they changed only gained lines.
- Found: the stop order never reaches the child. `accept` merges first and posts the stop review after; the merge
  closes the pull request, and GitHub ends the child's watch at once, so the review comes too late (flowmerge: "the
  session has unsubscribed from the PR automatically"). Both children ended at the merge with their handback copies in
  the store, which close takes; no stop copy was made (next item 2).
- The doorbell still offers a 3-minute check-in, "No CI wakes you here", for a child with no handback yet; the
  handback's review wakes the parent now, so it is not needed (next item 2).
**Plan 108, live** (2026-11-25, children `stopfirst` Haiku and `nocinudge` Haiku side by side, release 841489caaf6b):
both handbacks woke the parent by their reviews on the control pull request #222, as in plan 107, and both merged on
their first check with no CI (nocinudge #224, AC 3 of 3; stopfirst #223, AC 4 of 4). The older tests they changed
were read: nocinudge turned the test that wanted the 3-minute check-in with no CI into one that wants none (the
running-CI check-in test kept, renamed); stopfirst only swapped in a fake GitHub that records the orders. The release
in force still posted each stop order after the merge, so these children did not get it either: the fix works from
release after this plan.
**Plan 109, live: the stop order arrives** (2026-11-25, children `mergewait` Haiku and `controlbase` Sonnet side by
side, release 49a770b36989 with plan 108 in force): both handbacks woke the parent by their reviews on the control
pull request #227, and both merged on their first check with no CI (mergewait #228, AC 4 of 4; controlbase #229, AC 4
of 4); their older test files only gained lines. `accept` posted each stop order on the child's draft before the merge,
and it arrived: mergewait read it, exported `child-stop-2026-11-25-0525-2.db.gz`, uploaded it to its store folder and
ended, still seeing #228 open. Part 3a now works end to end: take holds a child until it watches, its handback wakes
the parent, and the stop order reaches it.
**Plan 110: why child uploads were refused** (2026-11-25, children `refkeep`, `sizecheck` and `sizefix`, all Haiku,
release 117d93ad8eeb): the classifier's refusal of nocinudge's upload (plan 108) named "data exfiltration", and the
refused call held the whole gzipped ledger as base64 text. The harness put it there: `fill.complete` swapped the
call's `sha256:<hash>:<path>` reference for the file's bytes, though the store skill says the app reads the file
itself. refkeep (#233) keeps the reference; sizecheck (#234) records a copy only when Drive's `fileSize` matches the
local file; sizefix (#235, added by revision 3 when the parent read #234) measures the file the upload call names
(its reference's path, or its inline base64), since a plan-close copy made from the harness's clone is exported
outside the session's working folder, and records a copy as before when its size cannot be known. All three merged on
their first check with no CI, each woken by its handback review, each stop order posted before the merge. This is no
way around the classifier: the call names the file by reference, as the Drive tool asks; whether the classifier
still refuses a child's upload is to be seen in the next plan with children.

**Plan 113, live: a revised card cannot reach a started child** (2026-11-26, children `childusage` and `mrrecord` Haiku,
`costreport` Sonnet): the rev 1 cards missed two files the work needs: a new write action needs its allow row in
`harness/gear/rules/actions.json` (`test_action.py` checks each), and accept merges in `utils/orchestra/land.py` while
`review.py` is at the 400-line cap. Both children asked; the user approved rev 2 with those files, and the answers went
as signed orders. Three gaps then showed. (1) A running child keeps its card plan: take answers "open already"
(`work.py`) and an order carries no card, so both edits were refused. (2) A child spawned again fails registration: its
issue and ticket row keep the rev 1 scope, and `tickets` opens no issue once a child has started (`issues.open_issues`).
(3) A stuck child's work is never committed: `step_done` commits only a green verify and a question pushes an empty
commit, so forgetting the children lost their work; a forgotten child takes no signed order and rightly ignores a plain
message. The four lost sessions cost about $2.70. The user chose to close the plan with childusage and plan the rest
again. Also seen: the doorbell runs the check and passes the MCP door's 60 s (it ran from the shell); a session copy
made from a folder with no repository made `project/sessions` in the store; the first mrrecord made a second `AISDLC`
folder beside the real one (cause not traced); the shell guard read the word `git` inside a ledger query as a git
command. The `Usage:` line gives one total per model, not per token type, so a cost needs the split.

**Plan 116, live: the debt of plan 113** (2026-11-26, `cardsync` and `costreport` Sonnet, `wipsave` and `mrrecord`
Haiku): each card named every file its work needs, and the parent stayed on its control branch, so the plan's base held.
mrrecord and cardsync merged on their first check. The parent read the code of each child that touches a gate before
accepting: cardsync (a card reaches a child only inside a signed order; a child holds the same key, so it could sign its
own order: the check could compare the changed files with the approved card), wipsave (sent back once: a child's tests
are never in its card, so a question left them out) and costreport (sent back: it wrote its own `assets/gate.js`, which
a republish would put over the user's password gate, and it keyed a child by name only, while names repeat across
plans). The first fix order to costreport failed its mac (its words held angle brackets and braces, likely changed on
the way), and the parent's round count then ran ahead of the child's: every later order was refused. The user approved
rev 2 with the fixes in costreport's card (same files and tests, so registration passed) and a new session took them
from its brief. Its page no longer loads `assets/gate.js` at all (rev 2 said no gate.js); the user chose to merge it and
fix that first in the next plan. Also seen: mrrecord's child thought its stop copy's fill tag needed a hash and did not
upload it; `tickets` and a plan-close export run from the harness's clone write into its folder, which the Drive tool
cannot read (export again into the working folder).

**Plan 119, live: the debt paid** (2026-11-26, `costpage`, `orderfix` and `storefix` Sonnet, `doorguard` Haiku): three
children ran at once and the fourth started when one was accepted. costpage, orderfix and storefix merged on their first
check; the parent read the code of each before accepting it, and ran each check and accept from the shell door (through
the MCP door they pass its 60 s). doorguard was sent back twice. Its first fix judged `git` only after a few known
runners (`find -exec`, `xargs`, a shell or a `-c` flag), so a commit run through awk, flock, setsid, script, su, tmux or
ssh would have passed: the old rule came back, with two exemptions only (a grep pattern, the JSON of a harness CLI
call). Then `rg --pre` names a program that runs on each file, so an rg call with it exempts nothing. Both send-backs
reached the child as signed reviews and it took them in the same session (their words were plain, as the release before
orderfix needs). The parent stayed on its control branch, so the plan's base held. This plan's work skill names
`ledger.cost_report`: plan 116's control branch could not, since a control branch cannot document what its children add.
Why the first mrrecord made a second `AISDLC` folder is still not traced. Not checked by the children: storefix ran no
live Drive call; `git_cli.py` may still judge a quoted `git` for the git rules; the wake-up line and the check-in still
name the MCP doorbell. Left for after this merge, outside the repository: `cli live update`, the store tidy (each move
and removal with the user's Allow) and the user's cost page, made by one `cost_report` call and republished behind its
password.

**Plan 120, live: the card guarded, true costs** (2026-11-26, `cardscope`, `childcost` and `pricecard` Sonnet,
`bellcall` Haiku): three children ran at once; pricecard started when childcost was accepted, from the newer main, since
both change `costs.py`, and merged with no conflict. The parent ran every check alone from the shell door and read the
code before accepting. Three were sent back once, each taking its fix order in the same session. cardscope failed open:
when git could not list the branch's files it named none, so the check stayed green; a gate fails closed. childcost's
tests fed a made-up answer: the platform's real record names `cache_read_tokens`, `cache_write_tokens` and
`last_served_model`, so cache tokens and the model were lost; it also set the tool calls to 0 and deleted older
`pl_notes` rows (the ledger only grows). pricecard's `seed_prices` filled `pl_prices` only when it was empty, so this
ledger would never get the 1-hour and long-card prices. The prices come from the API reference (cached 2026-11-03):
Sonnet 5.5 $2 and $10, cache read $0.10; Opus 5.5 $4 and $20, cache read $0.20; Haiku 5.5 $0.10 and $0.50 up to a
100K-token prompt, $0.50 and $2.50 above; a cache write costs 1.25 times the input price for 5 minutes and 2 times for 1
hour. The harness priced every cache write at the 5-minute rate and Haiku always on its short card: plan 119's four
children showed $3.34 where the platform's records of their sessions say $6.44. Seen live on release 114c5abea47d:
the shell door took an `orchestra reject` whose JSON held the word `git` (doorguard). The wake-up line now names the
shell doorbell, whose autopilot accepts a green child unread: for a child whose card touches a gate, ring through MCP
and read its code first (the orchestrate skill says so). Not checked by the children: a check red on a real change
outside a card; a record kept from a real archive answer; the anchor path from a release folder; the 1-hour refill
on this machine's transcripts. Left for after this merge, outside the repository: `cli live update`, `get_session` of
the plan 116, 119 and 120 children, `usage_backfill` with write true, and the user's cost page republished behind its
password.

**Plan 121, live: plan 120's two misses** (2026-11-26, `answertext` Haiku, `usagefix` Sonnet): after plan 120 went live
(release ec41cbc66503), archiving its four children kept no cost record. The answer reaches the hook as MCP text
blocks (a list of type text, the JSON inside a string), and `childcost.read` parsed only a plain string; its tests fed
plain strings, so no check could see it. The same release read this session's transcript again with the 1-hour split:
`keep_message` upserted only the types a message still had, so a message whose cache writes were all 1 hour kept its
old `cache_write` row beside the new `cache_write_1h` row. 3,895 messages held both with the same tokens: 16.0M
cache-write tokens counted twice. The parent found it by comparing the ledger with the transcript (13.5M cache-write
tokens in it, all 1 hour) and did not publish the page. Both children merged on their first check after a read of
their code. Left for after this merge, outside the repository: `cli live update`, `usage_backfill` with write true
(the repair), a query that no message holds both rows, `get_session` of the plan 116, 119 and 120 children, and the
user's cost page republished behind its password.

**Plans 121 and 122, live** (2026-11-26, release 3fae3acfe8f4): `usage_backfill` with write true repaired the ledger:
no message holds a `cache_write` beside an equal `cache_write_1h` (3,895 did), and all 24.4M cache-write tokens are 1
hour, the old total plus new messages (nothing lost). The archive answers of answertext and usagefix kept their records
($0.33 and $0.85), and `get_session` of the plan 113, 116, 119 and 120 children kept 15 records in all; plan 116's
costreport ran in two sessions and keeps one record, its first ($1.89; its second cost $1.45). bellcall seen live: the
check-in line names the shell doorbell with `/root/.harness/anchor.py`. The page then read $885.62 (parents $855.85,
children $29.77): pricing 1-hour writes at 2 times the input price adds about $73 to the parents. Its parent
cache-write column read 0, since every write is 1 hour and the page shows four types: plan 122 fixes the counts, and
the USD does not change. The children of plans 120 and 121 show 0 tool calls: their handback comments were not kept,
since the parent ran `check` without the doorbell.

**Plan 123, the report block** (2026-11-26, `pagefill` Haiku, `costrange` and `reportblock` Sonnet): the user asked
for one short call that turns a time range into a page filled by code from a predefined HTML file, never by the model.
The parts: data stays with its owner (`utils/ledger/costrange.py`), the generic filler and the template files live in
`utils/report/`, and the block `mcp/actions/report.py` joins them; one template per tool. pagefill and costrange ran at
once on a contract written into both cards (the same data keys); reportblock started when both were merged, since its
action calls their code. Two were sent back once: pagefill filled row values a second time (a title holding `{{x}}`
would change or fail: now one pass) and added its own data converter that imported `costpage.py`, which reportblock
deletes; costrange imported `costpage.py` too, did not lower the filter words, and showed the range in milliseconds.
reportblock merged on its first check. Live after the merge (release 891803c4a969): the range page of 2026-11-25 to
2026-11-26 holds 37 rows, $171.79 (parents $151.84, children $19.95), and its parent spend per day equals the
ledger's ($53.44 and $98.40); the all-time page (160 rows, $906.10: parents $876.33, children $29.77) was republished
to the user's artifact behind its password, which a browser still asks for. The three children cost $3.53 by their
platform records (pagefill $0.84, costrange $1.36, reportblock $1.33). The all-time title read `MR cost 0 to
2026-11-26`: plan 124 names it `MR cost up to 2026-11-26`.

**Plan 133, live** (2026-11-27, `checkhand` and `gatecard` Sonnet, `runsum` Haiku): the three handed back within 6
minutes of their start. The story kept a `handed back` row for each at its comment's GitHub time (01:40:21, 01:42:06,
01:42:22), before the parent's check: plan 126 seen live. checkhand's stop copy landed whole by file reference, 43,422
bytes in its export and in Drive (the other two copies were not compared). After the merge, get_session of plan 116
costreport's two sessions kept one record each ($1.89 and $1.45), and the 2026-11-26 page shows its sum, $3.34, where
it showed $1.89. No card had `gate: true` yet, so the autopilot's stop was not seen live.

**Plan 134, live** (2026-11-27, `xzcopy` Sonnet, `portsplit` Haiku): both cards said `gate: true`, and for each green
handback the shell autopilot checked the child and stopped with "touches a gate: read its code, then accept ... The
autopilot does not accept it"; the branch stayed unmerged until the parent read the code and accepted it: plan 133's
gate seen live. Left for after this merge: the plan-close copy as `.db.xz`, its upload and its record in the store.

**Plan 136, live** (2026-11-27, `heredocguard` and `orderchain` Sonnet, `childpage` Haiku): both gate cards were
checked green and stopped by the shell autopilot for the parent's read, as in plan 134. Each was sent back once after
that read: heredocguard because a here-string (`python3 <<< "..."`) still ran git unseen (the scanner keeps the word
after `<<<` as a redirect), orderchain for its line's separator (`, key` where its AC said ` | key`) and docstrings
that still described the shared key. Both took their fix in the same session and were merged. childpage asked for a
judge rule (`harness/gear/rules/actions.json`, outside its card: every write action needs one); the user approved a
revision (rev 2) that added it. Two harness bugs then stopped it. First, the answer's order went out with no card:
`review.answer` marks the child `fresh` before `with_order` gives the order, and `cardsync.changed` leaves a `fresh`
child out, so the order named the revised issue (`c5ed66…`) while the child held the old one (`96e4df…`) and refused
it. Second, the fresh session spawned after archiving that one could not register: after a revision, `orchestra
tickets` names the ticket upload folder after the revision's plan id (`P137-...`, `mcp/actions/orchestra.py` passes
`port.ticket(sid)["plan"]` to `issues.upload_words`, not `tickets.numbered`), while the child's take looks in
`P136-.../childpage`, which holds only the rev-1 ticket. The user chose to drop childpage; the store keeps a stray
`P137-...` folder with its revised `ticket.csv` (the store only grows). Costs from the platform's records: heredocguard
$1.05, orderchain $1.90, childpage $0.58 and $0.02. The order chain itself was not used: this plan's children were
briefed with keys before orderchain merged. Left for after this merge: the heredoc refusal seen live, the plan-close copy.
After the merge (plan 138's start): `python3 - <<'EOF'` and `python3 <<< '...'` naming git were refused before they
ran (`git run by another program (its heredoc or here-string names git)`), `cat <<'EOF'` alone printed its text; on
main 1127 tests passed and the doctor found 0 errors; the plan-close copy (294,960 bytes) was recorded as copy 181.

**Plan 138, live** (2026-11-27, `cardride` and `ticketfolder` Sonnet, `childpage` Haiku): the children were spawned
on the release with orderchain, so each brief held a chain anchor. cardride's stop order (round 1) was the first chain
order: its harness took it and uploaded its stop copy. ticketfolder was sent back once (a wrong download was kept as a
refused registration, which would end the child; `orderBy` was written inside the query text) and took that fix order
(round 1). Its local verify then failed on its own ledger export in `harness/.harness-export/` (the layout net read
every file under `harness/`), which the write gate would not let it delete; the user approved a revision (rev 2) that
added the nets' skip to its card. The parent published main (cardride merged) before answering, and the answer
(round 2) carried the revised card: ticketfolder took it, edited `harness/nets/__init__.py` and handed back, so
cardride's fix was seen live. childpage added a judge rule without `gate: true`; the parent checked it alone and read
its code first. `report.children` for plan 136: 3 children, $3.5481 (the platform's records: $1.05, $1.90, $0.58 and
$0.02), 84.1 working minutes; its rows follow the story, and childpage's 66.3 minutes count its blocked fresh
session as work (working time is an estimate). The rev-2 ticket uploads were skipped (they would have made a `P139`
folder). Costs: cardride $0.92, ticketfolder $2.23, childpage $0.64. Left: a file force-added inside a
`.harness-export` folder would escape the nets (it is git-ignored and outside every card); an export made from
`harness/` as the working folder still lands in `harness/.harness-export/`.

**Plan 141, so far** (2026-11-27, `lockparent` and `lockchild` Sonnet, `lockshape` Haiku, all gate cards):
lockshape and lockparent were spawned together; lockshape was read and merged (#323, $0.77). lockparent's card was
revised twice while it ran: rev 2 gave it `issues.py` (its text named the lock action, so the doctor failed), and rev 3
gave it the folder `harness/utils/orchestra/` and `render.py` (a revert of `render.py` was outside its card). Its next
handback was red with six files "outside its card", all under that folder, and the autopilot sent it back (round 3);
the parent answered at once (round 4): change nothing and wait. Three limits were found on the way. A revision cannot
add a child once one has started: tickets opens no issue for a new card then (`issues.open_issues`), so rev 4's child
`proofdir` was refused and the fix became the parent's own step (rev 5). `plan.merge` runs only in Deliver, after the
plan's last step. And the check runs from the published release (`anchor.py` routes to `state/live/<sha>`, never the
work tree), so a fix helps a child only once it is on main and published. Rev 6 therefore puts the parent's docs step
before lockparent and lockchild land: the control pull request merges, main is published, lockparent hands back again.
lockchild's folder holds three `ticket.csv` files, so its spawn will show the newest one registered (plan 138's fix).

**Plan 141, end, and plan 147, live** (2026-11-27): lockparent's handback was checked again on release a30af5b
(the check's folder fix): green, AC 6 of 6, nothing outside its card; the parent read its code and merged it (#322,
$4.24 for its whole session). lockchild was spawned on release 599fa35, downloaded its newest ticket from the plan's
number folder (plan 138's fix, seen live), and was refused at registration: "the ticket row and issue #320 name
different plans" (the issue's block named `aa4fe970...`, rev 3; the row `4dccc4a5...`, rev 6). The user chose to stop
it and fix next; it was forgotten ($0.23) and the plan closed delivered with the user's Allow to close without its
database (plan-close copy 190). Plan 147 opened new issues (#325, #326) at one revision and spawned both children at
once on release 599fa35: both registered with no refusal. ticketsync handed back after about nine minutes, green (AC 4
of 4), was read and merged, and main was published (release a1c0396). lockchild handed back green (AC 6 of 6, merged
with the newest main, so with ticketsync), was read and merged, and main was published (release ec58688). Costs:
ticketsync $0.55 (Haiku), lockchild $1.50 (Sonnet). Not seen live yet: a revision after ticketsync, where a ticket row
names its issue's older plan and the child still registers.

## What comes next, in this order

1. **Publish main right after the children merge**: run `cli live update` (on main) once the children are merged, so
   the shell doors run the new code; while a plan runs, keep the clone off `main` (a session start on `main`
   publishes by itself). Proven in plan 103: a handback waits (CI has not started on 09c6140cb86b: wait), not "no
   CI". Still to see live: `sessions/` written by a session copy. Seen in plans 140 and 149: a normal plan (no
   children) merged by `plan.merge` from end to end. In process it is checked since plan 107: `tests/e2e/test_flow.py` merges the flow's
   plan with a fake GitHub and no CI, sees it delivered, and a merged plan refuses a new edit.
2. **Autopilot: what is left** (part 3a works end to end since plan 109): seen in plan 133 that
   uploads by file reference (plan 110) land whole (checkhand's stop copy, 43,422 bytes in its export and in Drive),
   and none was refused as exfiltration. Still to see: a `plan.merge` that waits for GitHub (plan 109) when GitHub is slow after a push.
3. **The plan after 133**: done in plan 136: a key per child (the order chain: a child holds only its anchor) and a
   heredoc holding the word `git` (read as git run by another program, unless `cat` or `tee` alone writes it). Done in
   plan 138, the user's word (2026-11-27): fix the two bugs plan 136 found (an answer or fix order after a revision
   now carries the card; tickets name the upload folder by the plan's number), then build the children page again
   (`report.children`). Seen in plan 138: the order chain's first orders, and a revised card taken by a running
   child. Seen in plan 141: a child spawned after revisions downloaded its newest ticket from the plan's number folder. Done in plan 150: an export
   after a cd into `harness/` stays in the session's outer working folder. See live: a check red on a change outside a card; a copy
   from a folder with no repository in the harness project's `sessions/`; no second `AISDLC` folder.
   Seen in plan 134: gate cards stopped by the shell autopilot. From plan 123: more report tools, each
   one data function beside its owner and one template in `utils/report/templates/`, joined in the `report` block.
   From plan 125: a child that worked across midnight UTC is split as if it spent evenly over its working time (an
   estimate). Done in plan 133: a card's `gate`, `check` keeping the handback (its comment and story row), and a
   restarted child's cost summed over its sessions; a child's record from a real `archive_session` answer was seen
   in plan 123.
4. **xz copies**: done in plan 134, the user's choice: copies are `.db.xz`, about half the size of gzip (14.6 MB raw,
   2.96 MB gzip, 1.55 MB xz), so a long session stays under the 3 MB upload limit longer; older `.db.gz` copies stay
   readable.
5. The user was told (2026-11-24): `db/`, `tickets/` and `env/` take no new file; `env/` is needed until
   `AISDLC/.env` and `Aegis/.env` exist. `AISDLC/.env` holds one key, `GH_TOKEN`; the live test the user asked for
   is done (plan 106 notes): every Bash command has it, a read of env.sh is refused, and in the cloud GitHub never
   sees it (the proxy signs GitHub calls with the session's own connection). `Aegis/.env` is not there yet.
6. Older open items: removing the unused locked-test code (`acTests`, `lock`, `locked.py`): its design is
   `.claude/docs/locked-tests-removal.md` since plan 136 (about 50 files, four steps, each its own plan); step 1
   (refuse new `acTests`) is done in plan 140, the user's word; steps 2 (the parent's side: lockparent #322,
   lockshape #323, plan 141) and 3 (the child's side: lockchild #329, plan 147) are done, and `locked.py` is gone;
   step 4 (docs: `system.md`, `05b-orchestra-cloud.md`, `map.md`) is done in plan 149. A fix found while children run is the
   parent's own step: a revision adds no child once one has started, and `plan.merge` waits for the last step; spec 05 for the PC
   (`docs/05-orchestra.md`) is set aside; `ports.py` has room since plan 134 (231 lines); since plan 135 each new plan adds its
   handover test to `tests/nets/test_handover_plans.py`. Closed (2026-11-25): several children at
   once ran in plans 104 and 107; the shell-write gate follows a `cd` inside the command (`place_ops.shell_places`).
7. **Sessions** (`map.md`'s next part): its design is `.claude/docs/sessions-design.md` (plan 151), agreed by the
   user on 2026-11-28 as written (cloud host first, `.claude/docs/` only for harness children, memory joined at close).
   Step 1 (the registry) is done in plan 152; plan 153 made it read the platform's prefixed status words
   (`SESSION_STATUS_...`). Step 2 (the sessions block, orchestra moved onto it) is done in plan 154. Next: step 3
   (the request rule on a turn's origin), then step 4 (the memory flow at close), each its own plan.
