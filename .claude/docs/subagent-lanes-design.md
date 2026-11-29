# Subagent lanes: a design (plan 168)

**Status: a proposal for the user to agree on. Plan 168 writes no code.** Each step of the order below is its own
plan, approved in its own form. The specs and `system.md` stay the source of truth; this file says how the harness
gets there. The facts below are read from the code at main 37cb377 and from the probe of 2026-11-29.

**Paused by the user (2026-11-29, after plan 168):** the focus now is the sessions the user guides (plan 169:
they attach another repository only with the user's Allow); orchestra children stay as they are, for AISDLC cards.
The four choices below wait until the user takes this up again.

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
| Who made a call | the hook keeps kind, tool, input, session, cwd, response, mode and call; no agent | `utils/contracts.py` (`Event`), `hooks/io.py` (`read`) |
| The ledger's agent | the `agent` column of `act_tool_calls` and `act_skill_loads` is always written empty | `utils/ledger/activity.py` |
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
1. **Who.** The hook reads the subagent's id from Claude Code's hook input (when Claude Code sends one) into a new
   `Event.agent`; every row the ledger writes for the call keeps it in its `agent` column. If Claude Code sends none,
   the fallback is the lane's folder: a call whose folder or whose paths are inside `/home/user/lanes/p<N>-<name>` is
   that lane's, any other call is the parent's.
2. **A plan per agent.** The plan desk keeps the plan in force by session and agent: the parent's orchestra plan is
   the agent "", each lane's card plan is its agent's. The file gate, `verify` and `step_done` use the caller's plan. A
   subagent with no lane plan may read and never write.
3. **The card's worker.** A card names `worker`: `lane` or `child`. While AISDLC is private, a card of another
   repository must be a lane; form 1 shows it on each card's line.
4. **`orchestra.lane {name}`**, beside `spawn`: it cuts the branch, makes the folder, opens the draft pull request and
   answers the `Agent` call to make (the brief as its prompt, the card's model, in the background). The hook records
   the lane from that call, as `crew.autostart` records a child from `create_session`.
5. **The lane's work and handback.** The subagent works in its folder: its own tests, `cli verify` there, `step_done`,
   a push of its branch; its last report is its handback (changed, checked, not checked). The parent's check and
   accept are the ones children have.
6. **At once.** At most three lanes run together, the orchestra's limit; the parent stops one with `TaskStop` when the
   user says so.

## Unknowns, proven first
- Does Claude Code's hook input name the subagent? Step 1 reads it, if any, and a probe shows it in the ledger.
- Do a lane's edits, commits and pushes pass the auto-mode classifier? The probe of today passed reads only.
- Does a background subagent's report reach the parent while the parent waits, as the `Agent` tool says?

## The order of work
1. **Who**: `Event.agent` read from the hook input and kept in the ledger; one read-only probe subagent shows the id,
   or the fallback is taken.
2. **A plan per agent**: the plan desk, the file gate, `verify` and `step_done` by session and agent.
3. **Lanes in the orchestra**: the card's `worker`, `orchestra.lane`, the folder, the handback by report, check and
   accept as today.
4. **Live**: aegis `thanks` as a lane, beside one AISDLC lane, at the same time.
5. **Small fixes**: the allow rule of plan 166 out; the store folder's case; close's word.

## Risks
- One container for every lane: disk, processor and the parent's context are shared; three at most.
- The parent's cost grows by each lane's tokens: the cost report must count them by agent.
- A lane could touch another lane's folder: the gate refuses a write outside its own plan.
- If Claude Code names no subagent, the folder fallback is weaker: a call outside every lane folder counts as the
  parent's.

## For the user to decide
1. This order of work (recommended), or another.
2. A card of another repository: always a lane (recommended), or the user picks per card.
3. Lanes at once: three, the orchestra's limit (recommended), or another number.
4. If Claude Code names no subagent: the folder fallback (recommended), or stop here and keep E (other repositories
   worked by the parent itself).
