---
name: lanes
description: Subagent lanes (orchestra own) - each card of an orchestra run as an Agent subagent in its own clone, lanes at once, the lane brief, take with a lane, test_add, check and accept each lane, SendMessage orders. For the orchestrator and for each lane.
---
# Lanes (orchestra own)
A plan's cards can run two ways, and the plan says which (plan 195):

| Mode | Each card is | Start one with |
|---|---|---|
| `orchestra: {"mode": "session"}` (the default) | a child cloud session (skill `orchestrate`) | `run("orchestra", "spawn", {"name"})` |
| `orchestra: {"mode": "own", "atOnce": N}` | a **lane**: a subagent of this session, in its own clone | `run("orchestra", "lane", {"name"})` |

A lane works any repository this session holds, under this session's harness, with no cloud session of its own.
The ledger keeps it as a session of its own, `<session>~<name>`: its card plan, files, commits and tokens are its
own, apart from yours. Its report comes back to you when it ends.

## The plan
A full plan with `children` (the cards, as in `orchestrate`) and `orchestra`:
```json
"orchestra": {"mode": "own", "atOnce": 2}
```
- `atOnce`: the lanes that run together, 1 to 5. The user sets it per plan, by the task's speed and workload; lanes
  share this container (disk, processors, your context).
- Each card's `model` is its lane's model (`sonnet` by default; another type is the user's choice, in the form).
- Form 1 shows `Orchestra: own, N lanes at once` after the children. One Approve covers every lane.
- A card that changes the home's agent files (`.claude/`) cannot be a lane: run that plan as `session`.

## Start each lane
1. `run("orchestra", "lane", {"name": "<card>"})`. It opens the card's draft pull request, makes the lane's own
   clone at `<work>/lanes/p<plan>-<name>` (its origin is the unit's clone's), writes the lane's ticket, and counts the
   lane as running (at most `atOnce`). With `"path": "<context folder>"` (else `HARNESS_CONTEXT`), a card that names
   `features` gets both layers of each in its brief, as a child's; give the same `path` to `check` and `accept`, so
   the check names the features touched and the accept syncs the map.
2. Its answer is a short Agent call: make it exactly as given. The hook puts the whole call in place of the fill
   tag (the brief, the card's model, `run_in_background: true`) and keeps the launch.
3. Start the next lane the same way, up to `atOnce`. Then end your turn: each lane's report wakes you.

No issues, ticket files, control pull request or store copies are needed for lanes.

## The lane's own loop (its brief says the same)
| Step | Call |
|---|---|
| take its card: the hook binds this subagent to the lane | `mcp__harness__run` with `{"block": "orchestra", "action": "take", "args": {"lane": "<name>"}}` |
| write the tests of each AC, then the code, in its own clone only | Write/Edit, full paths |
| register each AC's test | `run("plan", "test_add", {"file", "behavior", "what"})` |
| verify until green: the only way it runs tests, never by hand. A long suite runs in a process of its own (plan 253): the call answers at once that it runs; call it again about a minute later, changing no file meanwhile, until it says passed or failed | `run("verify", "run", {"plan": "<card plan id>"})` |
| delete a file it made outside its card (a refusal names it) | `run("plan", "undo", {"files": [...]})` |
| commit | `run("plan", "step_done", {"message"})` |
| push its branch | `run("orchestra", "push", {})` |
| hand back, then end with one line | `run("orchestra", "handback", {"changed", "checked", "notChecked", "risks", "testsChanged"})` |
| a question outside its card, then end | `run("orchestra", "question", {"question"})` |
| after a question's commit, with nothing changed since: `step_done` adopts that commit (never `step_skip`) | `run("plan", "step_done", {"message"})` |

The hook stamps the lane's caller into each `mcp__harness__run` call, so the server runs it for the lane. A lane
never runs the harness's CLI in the shell (`lane.cli`), never asks the user, never merges, pushes only its own branch,
and writes only its card's files and its unit's tests (the child rules hold for it). Before its take, a subagent's
calls are yours, so it can write nothing of the lane.

## Check, accept, answer
When a lane's report comes back:
- `run("orchestra", "check", {"name"})`: as for a child, on its draft merged with the newest base, every AC needs a
  green registered test. Green: `run("orchestra", "accept", {"name"})` merges it and ends its card plan delivered.
- Not green: `run("orchestra", "reject", {"name", "why"})`. A question: `run("orchestra", "answer", {"name", "text"})`.
  For a lane the order is taken in its ticket at once (no signed message); the answer gives the `SendMessage` call to
  its agent: make it, and the lane goes on. A stop to a lane that ended (it handed back or asked: accept's stop) is
  taken in its ticket only: no message is sent, since one would wake it again.
- A lane that will not finish: `run("orchestra", "forget", {"name", "why"})`, then `TaskStop` its task if it still
  runs. Its card is not built: the close ends its card plan abandoned, removes its clone and closes its draft (plan
  207). A forgotten lane is not started again in the same plan (its key stays bound to its first subagent). A
  card that never started can be forgotten too (plan 253): nothing is stopped, and the close goes on without it.
  A later plan of this session may use a card name again (plan 255): its lane opens afresh, with a fresh ticket,
  and only the subagent launched for it takes it.
- `run("orchestra", "status", {})` lists the lanes with the children's states.

## Close
Your own files: a lane plan has no control branch, and `step_done` on `main` is refused once the lanes merged; the
refusal names the plan's base (the HEAD of the last approval) and the command that cuts the plan's branch there.
Commit each step on that branch, push it yourself, open its pull request, and merge it with
`run("plan", "merge", {"pr"})`.
When every lane is merged or forgotten and your own files are committed: `run("orchestra", "close", {})`. It waits
for no lane copy (a lane's rows are in your ledger), archives no lane, ends a forgotten lane's card plan abandoned and
removes the lanes' clones. It also removes a folder `p<plan>-<name>` left in the lanes folder by an older closed
plan when that clone is clean and pushed; one with a change, an unpushed commit or no upstream is kept and named,
and a folder of an open plan, or of a plan the ledger has not closed, is not touched. Then the plan-close copy, as
for any plan.

## Cost
A lane's tokens are read from its own transcript (beside this session's, under `subagents/`) into its own rows, and
`lookback.cost` and the cost page read those rows first, so each lane is a child row with no comment needed; its
handback's Usage line carries them too. All lane tokens are this session's bill.
