# Subagent lanes: a design (plan 168)

**Status: agreed by the user on 2026-11-30, in building.** Each step of the order below is its own plan, approved in
its own form. The specs and `system.md` stay the source of truth; this file says how the harness gets there. The facts
below are read from the code at main 37cb377 and from the probe of 2026-11-29.

Paused by the user on 2026-11-29 after plan 168, taken up again on 2026-11-30 ("Split into two modes, one is child
session, one is subagent lanes; keep this, make the new mode"). Step 1 is plan 194.

**Built in plan 195** (the user's word, "Give a full plan to the end"): steps 2, 3 and the cost of step 4's risks in one
plan; step 4, the live run, is its own plan after the merge; step 5 needed no work (plans 169 and 171 did all three).
How it is built, in short:
- A lane is a session of its own in the ledger, key `<parent>~<name>` (`utils/orchestra/lanes.py`). Its ticket holds a
  child role with its folder, so the plan code (the gate, verify, step_done, push, handback, check, accept) works per
  lane as per child. A plan per agent needed no new plan desk.
- Who: the hook routes a call of a subagent bound to a lane to the lane's key (`lanes.routed`). The binding is made at
  the subagent's first `orchestra.take` with `{lane}`, once the parent's Agent call of that lane was seen (note
  `lane.launch`); a lane has one agent, an agent one lane. The folder fallback was not needed: the hook input names
  the subagent (plan 194).
- The MCP server is told no caller, so the hook stamps `caller {lane}` into a lane's `mcp__harness__code` call
  (updatedInput) and the run tool runs it for the lane's session; a caller in any other call is taken off. A
  subagent's shell call of the harness CLI is refused (`lane.cli`); `plan.test_add` registers a lane's tests.
- `orchestra.lane` (beside `spawn`) opens the draft, makes the lane's local clone at `<work>/lanes/p<N>-<name>` (its
  origin the unit's clone's), writes the lane's ticket and its running crew entry, and answers the Agent call kept
  behind a fill tag (the brief of `utils/orchestra/lanebrief.py`, the card's model, in the background).
- An order to a lane is taken in its ticket at once and sent with `SendMessage`; accept ends its card plan
  delivered; close waits for no lane copy, archives no lane, ends a forgotten lane's plan and removes the clones
  (`utils/orchestra/lanelife.py`).
- A lane's tokens are read from its own transcript, `<session>/subagents/agent-<id>.jsonl` beside the session's
  (`utils/ledger/lanecost.py`), so its handback's Usage line carries them.
- Proven by unit tests and an end-to-end drill of two lanes (`harness/tests/e2e/test_lanes_drill.py`). Not proven
  until the live run: Claude Code's auto-mode classifier on a lane's edits and pushes, and the subagent transcript's
  place.

## Two modes, chosen per plan
| Mode | Who works the cards | Today |
|---|---|---|
| `orchestra session` | child sessions, one cloud session per card (`create_session`), as every orchestra plan so far | kept as it is |
| `orchestra own` | subagent lanes inside this session (the `Agent` tool), one lane per card | new, built by the steps below |

The plan says which mode it runs in, and form 1 shows it. In `orchestra own`, the plan also says how many lanes run at
once and each lane's model: the user sets both per plan, by the speed and the workload the task needs. Sonnet is the
default model; a lane on another model (Haiku, Opus) needs the user's form, as a child's does.

## Why
With AISDLC private, a child session cannot work in another repository: a new session holds a login for its one
repository only, so its setup cannot clone the harness (plan 163), and in a child nobody watches Claude Code's
auto-mode classifier refuses `add_repo`, with or without an allow rule (plans 165 and 167,
`private-harness-design.md`). The user chose (2026-11-29) to run orchestra workers as **subagents inside the parent
session** instead: the parent starts on AISDLC, so its harness is installed and gating; it holds every repository it
is given; and the user works in the same conversation. Child sessions stay for AISDLC cards that need a computer of
their own.

## The idea
One orchestrator session, started on AISDLC, holding every repository its plan names (attached at its start, or with
`add_repo` while the user is there to approve it). Its workers are subagents (the `Agent` tool), one **lane** each:

| Part of a lane | What it is |
|---|---|
| Folder | its own clone of the card's repository, made by the harness under `/home/user/lanes/p<N>-<name>`, outside every other clone |
| Branch | `orch/p<N>/<name>` from the unit's base, as a child's |
| Card plan | the card opened as the lane's own plan, kept for that subagent |
| Gate | the file gate and `step_done` use the plan of the agent that calls |
| Proof | its commits pushed to its branch and its draft pull request, then the check as today (merged with the newest base, each AC a green test, the card is the limit) and accept, which merges it |
| Talk | no comments and no doorbell: the subagent's last report comes back to the parent; a question is its report; the parent answers with `SendMessage` to that agent, which goes on |
| Memory | the parent's own ledger: no store copy per lane; each row names the agent |

## What exists today
| Piece | Today | Where |
|---|---|---|
| The orchestra | cards, ACs, tickets, the check (proof by each AC's tests, the card is the limit), accept, close, for child sessions | `utils/orchestra/`, `mcp/actions/orchestra.py`, `orchestra_parent.py` |
| Who made a call | since plan 194, `Event.agent`: the hook input's `agent_id`, empty for the main agent | `utils/contracts.py` (`Event`), `hooks/io.py` (`read`) |
| The ledger's agent | since plan 194, the `agent` column of `act_tool_calls`, `act_rule_decisions` and `act_skill_loads` names the subagent; a skill loaded with the guide tool keeps it empty (the server is not told who calls) | `utils/ledger/activity.py` |
| Plans | one plan in force per session: the ticket of the session | `port.ticket(sid)`, `utils/plan/` |
| A lane per plan | **missing** | `map.md` section 2: "A lane per plan: a worktree on the computer, a branch in the cloud" |
| Subagents | used for reading only; the Agent tool is not judged by any rule of its own | `gear/rules/` |

**The probe of 2026-11-29 11:23.** A read-only Haiku subagent (`Explore`) ran two shell lines in aegis,
`git -C /home/user/aegis log --oneline -1` and `ls /home/user/aegis`. Neither was refused or asked. Both were recorded
by the harness's hooks with a `start` and an `ok` row in `pl_maint_runs`, folder `/home/user`, **under the parent's
session id**; `act_tool_calls` shows `Agent`, `Bash`, `Bash`, `SubagentHandback`, **each with the agent empty**. So
the hooks fire on a subagent's calls and its gates apply, but the harness cannot tell its calls from the parent's.

## The limits
- A subagent runs in the parent's container: the same files, logins and hooks.
- One level: a subagent cannot start subagents of its own.
- Its tokens count on the parent session, and its report comes back into the parent's context (so reports stay short).
- It ends with the parent session: a lane's work is safe only once it is pushed.
- A shell call of a subagent runs in the parent's folder unless it changes folder, so the folder alone does not say
  which lane called.

## The design
1. **Who.** Claude Code's hooks documentation says the input of a hook fired inside a subagent carries `agent_id` and
   `agent_type`; the main agent's carries neither. The hook reads `agent_id` into `Event.agent`; every row the ledger
   writes for the call keeps it in its `agent` column (plan 194). If Claude Code sends none, the fallback is the lane's
   folder (the user's choice): a call whose folder or whose paths are inside `/home/user/lanes/p<N>-<name>` is that
   lane's, any other call is the parent's.
2. **A plan per agent.** The plan desk keeps the plan in force by session and agent: the parent's orchestra plan is
   the agent "", each lane's card plan is its agent's. The file gate, `verify` and `step_done` use the caller's plan. A
   subagent with no lane plan may read and never write.
3. **The plan's mode.** The plan names its mode, `orchestra session` or `orchestra own` (the user's choice: per plan,
   not per card); form 1 shows it, with each lane's model and the lanes at once.
4. **`orchestra.lane {name}`**, beside `spawn`: it cuts the branch, makes the folder, opens the draft pull request and
   answers the `Agent` call to make (the brief as its prompt, the card's model, in the background). The hook records
   the lane from that call, as `crew.autostart` records a child from `create_session`.
5. **The lane's work and handback.** The subagent works in its folder: its own tests, `cli verify` there, `step_done`,
   a push of its branch; its last report is its handback (changed, checked, not checked). The parent's check and
   accept are the ones children have.
6. **At once.** The plan says how many lanes run together (the user's choice, per plan, by the task's speed and
   workload); the parent stops one with `TaskStop` when the user says so.

## Unknowns, proven first
- Does Claude Code's hook input name the subagent? Step 1 reads it, if any, and a probe shows it in the ledger.
- Do a lane's edits, commits and pushes pass the auto-mode classifier? The probe of today passed reads only.
- Does a background subagent's report reach the parent while the parent waits, as the `Agent` tool says?

## The order of work
1. **Who** (plan 194): `Event.agent` read from the hook input and kept in the ledger; one read-only probe subagent
   shows the id, or the fallback is taken.
2. **A plan per agent**: the plan desk, the file gate, `verify` and `step_done` by session and agent.
3. **Lanes in the orchestra**: the plan's mode (`orchestra own`), its lanes at once and each lane's model,
   `orchestra.lane`, the folder, the handback by report, check and accept as today.
4. **Live**: aegis `thanks` as a lane, beside one AISDLC lane, at the same time.
5. **Small fixes**: the allow rule of plan 166 out; the store folder's case; close's word.

## Risks
- One container for every lane: disk, processor and the parent's context are shared; three at most.
- The parent's cost grows by each lane's tokens: the cost report must count them by agent.
- A lane could touch another lane's folder: the gate refuses a write outside its own plan.
- If Claude Code names no subagent, the folder fallback is weaker: a call outside every lane folder counts as the
  parent's.

## The user's choices (2026-11-30)
1. Order: the order of work above, one plan per step.
2. Mode: per plan, `orchestra session` (child sessions, kept) or `orchestra own` (subagent lanes, new).
3. Lanes at once: set per plan by the user, by the task's speed and workload, with each lane's model.
4. If Claude Code names no subagent: the folder fallback.
