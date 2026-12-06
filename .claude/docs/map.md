# The map of the brain

The harness is one brain. A session opens it in one folder (the core, `.claude/` with its config and its ledger) and
goes to work from there, on one repository or many. Every session runs under it, on the user's computer or in the
cloud, alone or with others.

This map is the frame for every later plan: each plan says which part it changes. Four parts are general, the same
everywhere; everything else is a plug-in.

**The target** is `system.md` (agreed on 2026-11-18): no `project.json`; a plan names its repository by URL and the
repository's own CI, protection and issues are the authority; children work on issues and are checked by CI and by
the parent's acceptance tests; two forms per piece of work. Where this map and `system.md` differ, `system.md` is
where the plans go.

```text
            THE BRAIN (one core folder, opened by every session, local or cloud)
   ┌──────────────┬──────────────┬──────────────┬──────────────┐
   │   Sessions   │     Plan     │      DB      │  MCP server  │   general: the same everywhere
   └──────────────┴──────────────┴──────────────┴──────────────┘
     plug-ins: blocks (GitHub, GitLab, Jira, Confluence, Drive...), pipelines (the dev harness...), units (repos)
                                   │
                   goes to work in: repo 1 → repo 2 → ... repo N
```

The user's specs (03 tools and blocks, 04 plan lifecycle, 05 orchestra, 12 database) describe the computer version.
The cloud version follows their general parts and leaves the details of each plug-in to its own plan.

## 1. Sessions: who works, alone or together

**In general.** Start, list, message, hand over and close sessions; work side by side on one machine or across
machines; a parent hands parts of a plan to children. A request that only the user may make is refused when the turn
came from another session.

| Done here | Missing | Next |
|---|---|---|
| Orchestra (`docs/05b-orchestra-cloud.md`): a parent plan with children as cloud sessions, each on its own branch and pull request, checked, landed, archived; the child's ledger in the Drive store first. The registry of sessions (`pl_sessions`, plan 152): one row per session the platform's answers showed, read by `sessions.list`. The sessions block (plan 154): `utils/sessions/cloud.py` owns the platform's session calls; `sessions.start`, `message`, `handover` and `close`; orchestra takes its calls from it | One session layer for the computer and the cloud (list, start, message, hand over, close); orchestra built on it instead of beside it | **The Sessions plan**: one session layer with two hosts; orchestra becomes one user of it |
| A child is bound by its brief and cannot ask the user. A harness child works in its home's clone and may change `.claude/docs/` files on a gate card (plan 157); a card that names any other agent file (`CLAUDE.md`, `.mcp.json`, `anchor.py`, `.claude/settings.json`...) is refused | Nothing for the cloud host: the user's own files stay the user's word | Done in plan 157 |
| A child gets the harness when its session starts: the environment's setup script clones AISDLC and installs it | A child of another repository cannot start while AISDLC is private: its session holds no credentials for AISDLC, so the setup cannot clone the harness (plan 163) | **Children of other repositories** (`private-harness-design.md`, plan 164), a proposal; agreed on A, whose probe (plan 165) found `add_repo` refused in a child in auto mode: the user chooses again. Plan 169: a session the user guides attaches another repository only with the user's Allow (`repo.attach`); the allow rule of plan 166 is out |
| Resume mode (plan 212): each turn's final reply is kept (`pl_replies`), every turn the user typed reaches the store, every copy keeps the last 20 turns, the rules and the newest ticket; `sessions.resume` loads the newest other session's copy and gives its brief; `sessions.rule` keeps the user's standing rules. Plan 214: each session's copies in its own folder, the sessions index `sessions.csv` at the store's top (session,address; children `<title>_child<k>`), and `sessions.resume {name}` loads a named session from it with four Drive calls; the start message names it. Fresh test sessions (Haiku, Sonnet 5.5, Sonnet 5) had used the platform's session list instead, and one refused the turn-end upload as data theft. Plan 219: the backup mode: its pace is a setting (`HARNESS_STORE_EVERY`, `ledger.store_every`), the harness's own upload is tried first when the user set an address, the model uploads only as the fallback. Plan 220: a load takes one resume call and then only the Drive calls, as the hook names each next one, and each session checks the index once after its own write | Takeover: moving an old session's open plan to the new session | **Takeover**, its own plan after the user's Approve, once resume is proven live |
| Subagents run in the parent's container, under its harness and logins; the hooks see their calls (probe of 2026-11-29) | Since plan 194 the ledger's `agent` names a subagent's calls, and since plan 195 each lane is a session of its own with its card plan | **Subagent lanes** (`subagent-lanes-design.md`, plan 168), a proposal; paused by the user (plan 169), taken up again on 2026-11-30 as the mode `orchestra own`, built in plans 194 and 195 (skill `lanes`); proven live in plans 196 to 207: up to three lanes at once, a forgotten lane, with fixes in plans 199, 203 and 211. Plan 249 found two gaps: a lane's verify of a long suite passed the MCP door's 60 seconds and timed out, and forget refused a lane that never started. Since plan 253 verify through MCP runs in a process of its own (call again until passed or failed) and forget takes a card that never started. Plan 254 found that a lane's key (`<session>~<name>`) stayed bound to plan 249's subagent and kept its ticket, so cards of the same names could not start; since plan 255 a lane opened for another plan gets a fresh ticket, and bindings and launches before that opening no longer count |
| The ledger marks a prompt that is not the user's own words (`docs/12-ledger.md`) and keeps each turn's origin (plan 155: user, checkin, github, peer, trigger, task); the rule `request.from_peer` refuses a request action in a turn another session or a scheduled task this session did not set caused, while the work a plan covers goes on | Nothing for the cloud host: GitHub events and own check-ins stay allowed, as the design says | Done in plan 155 |

## 2. Plan: the one way work is approved and proven

**In general.** A plan is data; the user approves the exact block in a form; only the files of the plan change; a
commit needs a green verify of the exact content; steps; delivery; close.

| Done here | Missing | Next |
|---|---|---|
| The plan desk, tiers, the approval form, the file gate, verify receipts, steps, the close form, settle (`docs/architecture.md`) | A lane per plan: a worktree on the computer, a branch in the cloud | With the Sessions plan, where parallel work needs it |
| The block and its answers as spec 04 says (PR 43, and the fixes of plan "Finish the Plan and DB parts"). A plan names its repositories by URL (`repos`), takes the test command of the one it works in, and the ready report says what the forge says (PRs 61 and 62; `project.json` is gone). A plan works in its repository's clone, found by URL from either door; with none it is refused and told `add_repo`, the clone, and a new present (plan 160); it is refused until the repository's own `CLAUDE.md` and `AGENTS.md`, when present, are read (plan 162) | Nothing for this part | **Repositories by URL**, parts 1 to 4 done (`repos-design.md`, plans 160 to 162) |
| Behaviours with registered tests; doors to widen a running plan | Delivery followed to its end: the CI of a pushed branch, unmerged commits on the close form | With the GitHub block |

## 3. DB: the brain's memory

**In general.** One ledger records every plan, approval, proof and action, by itself; evidence is hash-chained;
upkeep keeps totals and backups; the model reads it through one read-only query.

| Done here | Missing | Next |
|---|---|---|
| Every call, span, turn, prompt, file write, shell line, skill load and the tokens of each turn are recorded by the harness itself; a schema version with one upgrade door; upkeep; closures; chain check (PR 44, `docs/12-ledger.md`) | One memory across machines: each cloud machine has its own ledger; `ledger.join` (PR 81) joins downloaded copies into a memory beside it, but only by hand until plan 156: now each child's copy is downloaded and joined at its plan's close by itself, the memory upgrading itself first; copies of older plans and of other sessions still join by hand | The report and look-back tools reading the memory |
| The Drive store: a copy at checkpoints, a child's copy before it is archived (`docs/05b-orchestra-cloud.md`) | The transcript archive (raw session content) | Waits for the user's decision: it would go to Drive with every copy |
| Look-back (plan 188): the read-only block `lookback` reads a plan's story, the trace of a commit to its plan, its notes and reviews, and its cost, from the ledger and the memory; a review is asked at every close; plan numbers carry on from the store | Nothing for the cloud host | **Look-back** (`lookback-design.md`, plan 187), a proposal agreed on 2026-11-30, built in plan 188 |

## 4. MCP server: the brain's hands

**In general.** Three tools (`find`, `guide`, `run`); every ability is an action of a block behind `run`; a write is
judged by the rules; consent comes through a form; the surface reloads when its code changes.

| Done here | Missing | Next |
|---|---|---|
| The three tools; 11 blocks with 61 actions (`plan`, `git`, `ledger`, `orchestra`, `maint`, `verify`, `health`, `report`, `secret`, `sessions`, `lookback`); the shell door when the tools do not load; the harness updates itself at session start | A trusted way to plug in other MCP servers (the gateway) | A Plug-ins plan |
| 8 skills (`work`, `harness-dev`, `refused`, `store`, `orchestrate`, `report`, `secret`, `lookback`) | | |
| The `context` block (PR of plan 242), the 12th: repository maps in a context folder outside every repository, given by path or `HARNESS_CONTEXT`; `now` (where you stand, next calls), `where` (a feature's files and tests), `map` (a first draft from the code); the skill `context`. Two layers since plan 244: the semantic one (each feature's does, why and ac, written by people) and the code one (importers and the tests a change reaches, computed from the clone: imports, test names, the fast runner's map); `feature` gives both for one feature, `impact` for changed files with the verify line for only the tests they reach. Children use them since plan 245: a card names its `features`, spawn's brief carries both layers of each and tells the child to run impact before its handback, and check reruns the tests the child's own change reaches and names the features it touched with their ac. The map follows the code since plan 246: `sync` brings it to a commit from its last row in one `checkpoints.csv` (paths, new features, `does` drafts), `note` writes a feature's why and ac (the folder is outside the repository, so no hand edit), and the harness syncs by itself at `step_done` (with `HARNESS_CONTEXT`) and at the parent's `accept`, drafting the step's behaviours or the child's ACs as `[from <id>]`; built and seen live with three Sonnet children (features in their briefs, reached tests in each check, the map synced at the last merge). Plan 256 closed the gaps, built by five Sonnet lanes once plans 253 and 255 fixed lanes: a lane's brief gets the features part (the lane's `path`); accept drafts each AC from its own kept tests, only into files that merge changed, names the ACs it placed nowhere and writes the base branch in the row; sync `registry: true` fills empty ac by a strict rule and caps each list at 20 names; `now` names the pull request and CI; `plan_revise` refuses an item set to null. Seen live: briefs with features, ACs on their own features only, the null refused, now's pull request and CI lines. Plan 262 closed the rest with six Sonnet lanes and three steps of its own: sync `registry: true` also fills empty ac from the plans' behaviours in the ledger; drafts count the files a test reads by the fast runner's map, whose reader took the map's `modules` wrapper for the modules and so never matched one (fixed); a lane's brief names `impact` with the folder; a red verify names its failed tests, which the door now keeps from the whole output; a drafted `does` is the docstring's first sentence; `step_done`'s refusal for a moved repository names the commit the plan expects and the command that cuts the branch there (seen live twice: each approved revision moves the base to the HEAD of that approval). Plan 271, four Sonnet lanes: every full verify keeps the fast map (it knew 14 test modules, after one verify 206); a test module that moves the repository's branch or HEAD fails, named, and a switched branch is put back (on its first CI run it caught test_plan, which cut plan/p1-<hex> branches in the real clone, now fixed); a lane's cost counts only its own plan's rows (plan 249's lanefeat $0.46, plan 256's $1.63, no longer one sum); verifybg reads failed tests with verify's own parser. Plan 276: the 20 stray plan/p1-<hex> branches are deleted (each held nothing main lacks); an own-mode close also removes lane folders left by older closed plans when clean and pushed (plan 249's three go at this plan's close); three Sonnet reviewers read the 252 drafted rules against the code and 18 were flagged: 11 fixed with note (moved to the feature whose code does it, a wrong name corrected, repeats dropped), 1 half, 1 kept, 5 not applied. Plan 278, three Sonnet lanes: note takes clear (why, ac) to drop a why or a feature's last rule, and the 5 repeated rules are cleared with it; the test-run guard also compares local branches, and a module that leaves a new branch fails, named (the branch is deleted when an older branch holds its tip, so no commit is lost); in the parallel run a module the guard flags runs again alone after the pool, and only one that moves the repository alone fails. The two rows above keep their old counts, which tests pin: today there are 12 blocks with 78 actions and 11 skills (with `lanes`, `fullreport`, `context`) | a module that moves the repository only when run beside others is cleared when run alone (the guard still puts the branch back and the run names it); a branch made by hand in the same clone while a test run goes may be taken for a module's (deleted when an older branch holds its tip, so no commit is lost); a cleared why is kept as an empty string; the drafted rules were read by a model, not a person | A person's read of the drafted rules |
| The skills table (plan 161): `plan_present` and a child's `take` are refused until the work's skills are read in the session's current epoch, and the repository's own `CLAUDE.md` and `AGENTS.md` (plan 162) | | |

## 5. Plug-ins

A plug-in is chosen per brain. It never changes how the four parts work; it adds actions, rules or a pipeline.

| Kind | Here | On the computer |
|---|---|---|
| Blocks | GitHub (pull requests through `gh api`), Google Drive (the ledger store) | GitLab, Jira and Confluence (`twg`), docs, context, host, overlay, servers |
| Pipelines | `base`, the floor every session runs (`assemble/pipelines/base.json`) | A pipeline per unit; the dev-harness pipeline |
| Repositories | Named by URL in the plan (`repos`: url, base, verify, path); a card's unit is one of them | Every repository with its own documents and skills |

A plug-in plan adds its block, its rules and its tests, and names in this map which part it serves.

## 6. The order of the next plans

1. **Sessions**: one session layer for the computer and the cloud; orchestra on top of it as `system.md` describes
   (issues, the ticket CSV, CI as the gate and the doorbell, signed orders, two forms); children that can work on the
   harness itself; Drive `db/` copies joined into one memory. Its design, a proposal for the user to agree on, is
   `sessions-design.md` (plan 151): six steps, each its own plan. First now: **children of other repositories**
   while AISDLC is private (plan 163 found it); its design, a proposal for the user to agree on, is
   `private-harness-design.md` (plan 164): four steps, each its own plan. Its probes (plans 165 and 167) closed
   that way; the user chose **subagent lanes** instead: orchestra workers as subagents in the parent session, one
   lane each; its design, a proposal, is `subagent-lanes-design.md` (plan 168). Agreed on 2026-11-30, it is built
   as a second mode beside the child sessions, `orchestra own`: plan 194 (who made each call) and plan 195 (the rest,
   proven by a drill of two lanes); proven live in plans 196, 200, 204 and 207 (up to three lanes at once, a
   forgotten lane), and in a child session in plan 206, with fixes in plans 199, 203 and 211. Next: Plug-ins (4).
   Before it, at the user's word: the resume mode, plan 212 (each turn's reply and the user's rules kept, an old
   session's brief loaded from the store by `sessions.resume`), resume by name, plan 214 (the sessions index
   `sessions.csv` and one folder per session), a load in 5 calls and the index checked after a write, plan 220,
   then takeover of an old session's open plan, plan 226 (each step pushed and backed up at once, `plan.takeover`,
   and the user's Approve moves the plan here; a plan with children or lanes not yet).
2. **Repositories by URL** (was "Units"), now done. Before its design, done already: `project.json` removed, the plan
   names its repositories, the ready report, protected branches read from the forge (PRs 61 and 62). Its design, a
   proposal for the user to agree on, is `repos-design.md` (plan 159): four steps, each its own plan, all done: a plan
   in its repository's clone (plan 160), the skills table (plan 161), the repository's own documents and the ready
   check in `system.md` (plan 162).
3. **Look-back**: trace, notes, reviews, cost by plan. Its design, a proposal for the user to agree on, is
   `lookback-design.md` (plan 187): a read-only block `lookback` (a plan's story, the trace of a commit, notes and
   reviews, cost by plan), five steps. Agreed by the user on 2026-11-30 as recommended, and built in one plan, plan
   188, as the user asked: the block `lookback` (plan, trace, notes, cost), a review at every close, and plan numbers
   that carry on from the store.
4. **Plug-ins**: the gateway for other MCP servers, then each block the user names.

Each is one total plan, approved in one form, built step by step through the harness.

The old locked-test way (`acTests`, `lock`, `locked.py`) is removed: plans 140, 141 and 147 changed the code and
plan 149 the docs; `locked-tests-removal.md` (plan 136) keeps the design and its record.

## 7. Open items (noted 2026-12-02, for a later session)

The store script (`harness/ggdrive/`) works live: the loader runs `upload.gs` from main, turn-end copies go through
it, and `report load` listed 514 copies and joined 14 through it with no Drive call by the model (plans 234, 235).

**For the user to set (no code):**

| Item | Why | How | Check |
|---|---|---|---|
| `GITHUB_TOKEN` in the Google script | the loader asks GitHub's API about main with no token; Google's servers share GitHub's 60 calls an hour for that, so GitHub sometimes answers 403 (seen once, 2026-12-02 15:28 UTC, in another session) and that upload falls back to the model | GitHub: Settings, Developer settings, Fine-grained tokens, new token: Public repositories (read-only), no permissions. Apps Script: Project Settings, Script Properties, add `GITHUB_TOKEN`. No new deployment. Never in a chat | the script's address still answers `ready (main ...)`; `GitHub answered 401` means a wrong or expired token |
| `HARNESS_STORE_EVERY` from 50 to 1 | new machines back up a copy after every typed turn (this one is set to 1 by `store_every`) | the environment's settings | `run("ledger", "store_status", {})` says every typed turn |

**Later plans, named but not started:**

1. The loader keeps the last checked `upload.gs` (for example in Script Properties) and runs it when GitHub refuses,
   so a 403 costs nothing. Needs one paste of the new `loader.gs`; only if the token is not enough.
2. Handback, stop and plan-close copies through the store script too, as turn-end copies are, so they need no Drive
   call by the model (a child's Drive folder create was refused once by the auto-mode check).
3. The script's listing fits Claude Code's 60 s tool limit: one Drive search in the script instead of the folder walk
   (104 s for 514 copies), or a listing that runs in the background and is collected by the next load call.
4. The other 15 SQL texts written in two or more files (mostly `pl_notes`) get one owner each, lowering the `sql`
   net's budget; the 116 doc-wording tests go down the same way (`doctext`). The 71 plan-number notes go down by
   themselves: a step that touches a file rewords its notes (`history`, exact since PR 420).
5. The 24 upward imports inside utils (`layers_net.upward` lists them; most are ledger reaching up to forge, plan,
   sessions and orchestra, and plan reaching up to orchestra): one function moved down to its owner per plan, each
   lowering the `layers` budget.
6. A touched file leaves with no copied SQL and no doc-wording test, as it now leaves with no plan-number note: harder
   to scope (which copy is the owner, which test is about wording), so not built yet.

**Checks still owed:** the live takeover test of plan 226 with the user; a new session lists the core skills
(seen in this session after plan 233).
