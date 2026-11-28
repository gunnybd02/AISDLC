# The Sessions layer: a design (plan 151)

**Status: a proposal for the user to agree on. Plan 151 writes no code.** Each step of the order below is its own
plan, approved in its own form. The specs stay the source of truth; this file says how the harness gets there.
**Agreed by the user on 2026-11-28, as written (the choices at the end). Step 1 is done (plan 152).** Steps 2 and 3
are done in plans 154 and 155. Step 4 is done in plan 156. Step 5 is done in plan 157.

## What the map asks for
`map.md` section 1 (Sessions) and section 3 (DB) name four things:
1. **One session layer for the computer and the cloud**: list, start, message, hand over and close sessions; work side
   by side on one machine or across machines; orchestra built on it instead of beside it.
2. **Children that can work on the harness itself** (today a child is refused any change of `.claude/`).
3. **"Only when the user asks"** as a general rule for request actions: a request only the user may make is refused when
   the turn came from another session.
4. **One memory across machines**: the Drive store's ledger copies joined into one memory.

## What exists today
| Capability | Today | Where |
|---|---|---|
| Start | cloud only, as an orchestra child: `spawn` answers the `create_session` call, the model makes it, the hook records the child from the answer | `mcp/actions/orchestra.py` (Spawn), `utils/orchestra/crew.py` |
| Model of a new session | Sonnet by default; another model needs the user's Allow in a form | `utils/forge/sessions.py` |
| List | none: the harness keeps its own crew of children; the platform's `list_sessions` is never used | `utils/orchestra/crew.py` |
| Message down | a signed order (fix, answer, stop), posted as a review on the child's draft; `send_message` is the fallback | `utils/orchestra/orders.py` |
| Message up | the child's words are comments on its draft pull request; a child never messages its parent | `utils/orchestra/talk.py` |
| Wake | GitHub events on the watched pull requests and a timed check-in ring the doorbell; the autopilot checks and accepts | `utils/orchestra/doorbell.py`, `utils/orchestra/autopilot.py`, `utils/orchestra/draft.py` |
| Hand over | `orchestra.release` gives a child's session back to the user | `mcp/actions/orchestra_parent.py` (Release) |
| Close | `orchestra.close`, then each child's `archive_session` call once its ledger copy is in the store | `utils/orchestra/cleanup.py`, `utils/orchestra/land.py` |
| Cost | the hook reads `get_session` and `archive_session` answers for a child's cost | `utils/ledger/childcost.py` |
| Who asked | a prompt that is not the user's own words (a notification, another session's message) is marked `from_peer`; no gate reads the mark (plan 151; since plan 155 each turn keeps its origin and a rule reads it: Done so far) | `utils/ledger/activity.py` (`from_others`), `docs/12-ledger.md` |
| Memory | `ledger.join` merges downloaded copies into a memory beside the ledger, and `db_query` with `memory: true` reads it (PR 81); it runs by hand, on files already downloaded | `utils/ledger/join.py`, `mcp/actions/ledger.py` |
| Children and `.claude/` | a unit's commit that holds `.claude/`, `CLAUDE.md`, `.mcp.json` or `AGENTS.md` is refused (`commit.agent_files`), so a child cannot change the harness's docs (plan 151; found in plan 157: that holds only outside the home's clone, and since #137 and #149 `take` moves a harness child whose card names `.claude/` to its home's clone, where the commit passes) | `gear/rules/git.json`, `gear/translate/git_rules.py` |
| Computer host | none in code: spec 05 for the PC (`claude --bg`, a worktree per child, respawn) is set aside | `docs/05-orchestra*.md` |

## The design
### 1. One registry of sessions
One table in the ledger keeps every session this session started, adopted or heard from: its id, host (cloud,
computer), role (self, child, peer), plan and card, model, state (starting, running, waiting, ended, archived), parent,
first and last seen, and cost. The hook fills it from the platform's answers it already reads (`create_session`,
`get_session`, `archive_session`) and from `list_sessions`. The platform stays the truth for a session's state; the
registry keeps what the harness saw and when. The crew stays orchestra's view (rounds, checks) and names the session
by its id. A new table is a schema version with one upgrade door (`docs/12-ledger.md`).

### 2. One sessions block, two hosts
One block of actions; each answers the one platform call to make, as `spawn` does today (harness code never calls the
platform itself), and the hook records the answer in the registry:

| Action | Cloud host | Computer host |
|---|---|---|
| `sessions.list` | `list_sessions` (children of this session), `get_session` | later |
| `sessions.start {brief, title, model, plan?}` | `create_session`; the model gate of `forge/sessions.py` applies | later: `claude --bg` in a worktree |
| `sessions.message {sid, kind, words}` | the signed order as a review (`orders.give`), `send_message` as fallback | the same order format |
| `sessions.handover {sid, why}` | the session leaves its role and stays for the user (today's `release`) | the same |
| `sessions.close {sid}` | `archive_session`, once its ledger copy is in the store | later: stop the process |

Orchestra keeps its own rules (cards, checks, rounds, gates) and calls these actions instead of naming the platform's
tools itself (`crew.py`, `orders.py`, `cleanup.py`, `land.py`).

### 3. Who asked: the request rule
A turn has an origin: the user (a typed prompt), this session's own check-in (its scheduled task), a GitHub event on a
watched pull request, or another session (a peer's message). The ledger records it with each turn; today it records
only `from_peer`. **Request actions** are those only the user may ask for: start a session outside an approved plan's
cards, hand a session over, close or archive a session no plan of this session started, message a session that is not
this plan's child, and load keys. One rule refuses them when the turn's origin is a peer, and says the way: ask the
user. The work an approved plan covers (its cards' spawns, checks, accepts, orders to its children) is no request, so
the autopilot goes on working on check-ins and GitHub events.

### 4. Children that work on the harness
A gate card may name paths under `.claude/docs/`: its door and the commit gate allow exactly those paths for that child.
`.claude/settings.json`, `.mcp.json`, `CLAUDE.md` and `anchor.py` stay the user's word, for every session. The
harness's skill docs (`harness/mcp/skill_docs/`) are already code paths a card may name.

### 5. One memory
The join exists; the flow is missing. At `orchestra.close` each child's ledger copy is downloaded from the store by
reference and joined into the memory, so the report and later look-back tools read one memory. To prove first, in the
step itself: a Drive download of a `.db.xz` copy lands as a file the harness can read.

### 6. The computer host
Two ways: (a) the harness runs on the user's computer (Claude Code there): sessions are local processes (`claude --bg`),
each plan in its own worktree (the lane per plan of `map.md` section 2); (b) a cloud session attaches a folder of the
user's computer through Remote Control and runs commands there. A cloud session cannot test either without the user's
machine, so the actions keep a host field from step 2, and the computer host is its own plan once the user attaches a
machine.

## The order of work
Each step is one plan, green on its own; none breaks a running child.
1. **Registry**: the table, the hook filling it from the platform's answers, and `sessions.list`. Orchestra unchanged.
2. **Sessions block, cloud host**: start, message, hand over, close; orchestra moved onto it with the same behaviour and
   tests (gate cards, read before accept).
3. **Request rule**: the origin of each turn, and the rule on request actions.
4. **Memory flow**: the download proven, then each child's copy joined at close.
5. **Harness children**: `.claude/docs/` paths in a gate card.
6. **Computer host**: when the user attaches a machine.

## Risks
- Orchestra is a set of gates: moving it onto the block (step 2) must keep every test green; the parent reads each
  gate card's code before accept.
- A rule on a turn's origin could stop the autopilot: own check-ins and GitHub events stay allowed, and step 3 tests
  that before the rule is on.
- The registry repeats what the platform knows: it never decides a session's state alone; the platform's answer does.
- A child that may change `.claude/docs/` could change the docs that guide the next session: only the paths its gate
  card names, and the parent reads them before accept.

## For the user to decide
1. Agree on this order of work, or name another.
2. Cloud host first and the computer host when you attach a machine (recommended), or both hosts now.
3. Children on the harness: `.claude/docs/` only (recommended), or more; settings, `.mcp.json`, `CLAUDE.md` and
   `anchor.py` stay yours either way.
4. Memory: each child's copy joined at plan close by itself (recommended), or only when you ask.
5. Request actions: the list in part 3 (recommended), or name others.

**Decided (2026-11-28, the user's answers in the form):** the order of work and the request actions as written; the
cloud host first, the computer host when the user attaches a machine; children on the harness: `.claude/docs/` only;
memory: each child's copy joined at plan close by itself.

## Done so far
- **Step 1, the registry (plan 152, `registry` #335):** schema version 3 adds `pl_sessions`; the hook keeps one row
  per session from the answers of `create_session`, `get_session`, `list_sessions` and `archive_session`
  (`utils/sessions/registry.py`); `sessions.list` reads it and names the `list_sessions` call that refreshes it;
  `ledger.join` takes a copy of an older version through a scratch upgrade. Seen live: a real `list_sessions` answer
  kept five rows with the right parent, role and plan, and an `archive_session` answer set state, model and cost.
  Found live: the platform's status words carry a prefix (`SESSION_STATUS_ARCHIVED`,
  `SESSION_STATUS_BUCKET_COMPLETED`) that the registry does not read yet, so a session only listed has no state; a
  small fix comes before step 2.
- **The status words (plan 153):** `state_of` reads `session_status` and `status_bucket` without their
  `SESSION_STATUS_` and `SESSION_STATUS_BUCKET_` prefixes; archived wins, then the bucket (working, blocked,
  review_ready, completed, failed), then the status (pending, running, idle). Its test uses the answer shapes seen live.
- **Step 2, the sessions block (plan 154, `sesscalls` #340, `orchmove` #341):** `utils/sessions/cloud.py` is the one
  owner of the platform's session calls (create, send message, archive, list, get session) and has its own `cloud_id`;
  no file under `utils/sessions/` imports orchestra (a test pins it), so orchestra can use it without an import circle.
  `sessions.start` keeps the `create_session` call (fill) under the same model gate; `sessions.message` answers the
  `send_message` call to a session the registry knows; `sessions.handover` marks a session handed over with why;
  `sessions.close` answers the `archive_session` call and refuses a child of this session's plan that still runs.
  Orchestra's brief, orders, land, cleanup and crew take the calls from `cloud.py`, and `release` also marks the
  session handed over; `doorbell.py` (`send_later`) and `draft.py` (`subscribe_pr_activity`) still name the server
  for tools that are not session tools. Seen live: the archive of `orchmove` was given by `sessions.close`, and the
  registry kept both children of plan 154 from the platform's answers with model, cost and state archived.
- **Step 3, the request rule (plan 155, `turnorigin` #345, `reqrule` #346):** each turn keeps its origin as `origin`
  spans (`utils/ledger/origin.py`): `user` for a typed prompt, `task` for a background command or agent notice, and
  one word per notification the turn reads: `github`, `peer`, `checkin` (a scheduled task whose id this session's
  `send_later` or `create_trigger` answer gave, kept as a `mine` span) or `trigger` (any other). A notice that only
  says notifications wait keeps none, so the read alone gives each origin; a turn with no word the harness can read
  counts as `peer`. The rule `request.from_peer` (`gear/translate/request.py`, `gear/rules/request.json`) refuses a
  request action in a turn whose origin holds `peer` or `trigger`: `sessions.start`, `sessions.handover`,
  `orchestra.release`, `secret.expect`, a `create_session` the harness did not keep, and `sessions.message`,
  `sessions.close`, `send_message` or `archive_session` to a session that is no child of this session's plan. The
  work a plan covers (spawn and its kept call, check, accept, orders to and the archive of its children) stays
  allowed in any turn, and user, check-in, GitHub and task turns refuse nothing new (the design keeps GitHub events
  and own check-ins allowed). The send-back of `turnorigin`: its first handback read the kinds of a waiting notice's
  summary, so an own check-in turn would also have read `trigger` and `task`, and its text form missed the live
  header (`--- Notification 1 of 1 · id: … · origin: … ---`). Seen live: a check-in set before the release read
  `trigger`, a typed turn `user`, a GitHub event turn `github`, and a check-in set after it kept its id as `mine`
  and its turn read `checkin`.
- **Step 4, the memory flow (plan 156, `memflow` #349):** proven first, while planning: a Drive download of a
  `.db.xz` copy is saved by Claude Code to a file and answered with its path, so no byte reaches the model. Found then:
  this session's memory was of version 2 and never upgraded, so a copy of version 3 could not be joined (`no such
  table: main.pl_sessions`). Now `join.opened` upgrades an older memory through the one upgrade door, on a scratch
  copy that replaces it only when whole, its rows and its list of joined copies kept. At a delegated plan's close,
  `orchestra.close` (and the autopilot's close) names one `download_file_content` call per child copy in the store
  and keeps each as expected (`state/copies-expected.json`, for an hour); the hook catches the answer of that
  download (`utils/ledger/fetch.py`, beside the vault's catch in `build.run_hook`), joins the saved file into the
  memory, deletes it and shows one line in its place. A download no close expected, or the file `secret.expect`
  named, stays as before; a copy is joined once. Seen live: on the published main the memory upgraded itself, kept
  its four older copies, and joined turnorigin's stop copy (486 rows), read with `db_query` and `memory: true`.
- **Step 5, harness children (plan 157, `harnesskids` #352):** found while planning: a child was not refused
  `.claude/` as this design said (since #137 and #149 `take` moves a harness child whose card names `.claude/` to its
  home's clone, where `commit.agent_files` lets the commit pass); the gap was the other way: a card could name
  `CLAUDE.md`, `.mcp.json`, `anchor.py` or `.claude/settings.json`. Now `card.agent_path_faults` refuses at
  `plan_present`, with why, any `change` path under `.claude/` but `.claude/docs/` files, and `CLAUDE.md`,
  `CLAUDE.local.md`, `.mcp.json`, `AGENTS.md` and `anchor.py` anywhere; a card that changes a `.claude/docs/` file
  must be a gate card, so the parent reads it before accept. `read` and `tests` are not narrowed. The orchestrate skill
  says it. Seen live: the child wrote and committed its own dated entry in `05b-orchestra-cloud.md` from its home's
  clone, its check was green, I read it and accepted it, and the entry is on main.
