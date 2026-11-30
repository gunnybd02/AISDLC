# Look-back: a design (plan 187)

**Status: a proposal for the user to agree on. Plan 187 writes no code.** Each step of the order below is its own
plan, approved in its own form. The specs and `system.md` stay the source of truth; this file says how the harness
gets there. The user's specs 03 and 04 are not in this repository: this design follows `map.md`, `system.md` and
`12-ledger.md`. The facts below are read from the code and the ledger at main 81136db.

## What the map asks for
`map.md` section 3 (DB): "Tools to look back: trace commits to plans, notes, review annotations by plan". Section 6,
item 3: "Look-back: trace, notes, reviews, cost by plan". `system.md` section 9: "The trace: form 1, ticket row,
issue #N, branch, commits "#N", CI runs, parent's check, merge, close; a ledger row at every step."

## The four questions
Look-back reads the record back in plain answers. It answers four questions, each by plan:

| Question | What the answer holds |
|---|---|
| 1. Why is this code here? (a commit, or a line of a file) | its plan, the user's approval, the step, the verify that proved it, the pull request that merged it |
| 2. What did plan N do? | its story: title, revisions, approval, steps and commits, verifies, behaviours, children and their rounds, pull requests, the close, refusals, time |
| 3. What did we learn? | the notes kept for the plan and the reviews written of it |
| 4. What did it cost? | the tokens and USD of the parent and of each child |

## What exists today
| Capability | Today | Where |
|---|---|---|
| The record | **done**: every plan, revision, approval, commit, verify, behaviour, child, merge, close and the tokens of each turn are recorded by the harness itself (here: 266 commits, 377 verifies, 559 child rows, 278 merged pull requests, 154 closes) | `docs/12-ledger.md` |
| Reading it | **raw SQL only**: one SELECT, read only, at most 200 rows, over about 40 tables the model must know | `ledger.db_query` |
| Summary views | `pl_retro_plan`, `pl_retro_session`, `pl_retro_rule`: the parent's turns only, so a child's cost is not in them | `utils/ledger/schema.sql` |
| One memory | each child's copy joins it at its plan's close (19 copies and 21 sessions now); the parent's own copies of other sessions join only by hand, so a new session sees no older plan | `utils/ledger/join.py`, `fetch.py` |
| Commit to plan | `rec_commits` keeps the plan of each commit `step_done` made, on this machine only; a step commit's message names no plan; a plan's merge commit is "Merge pull request #N of plan P"; a child's merge is "Merge <name> (pull request #N)", from its branch `orch/p<plan>/<name>`; a child's commit starts "#N name: ", and issue #N is titled `[p<plan>] ...` | `utils/plan/ship.py`, `utils/orchestra/land.py`, `brief.py` |
| Cost | **done as a page**: `report.mr_cost`, one row per merged pull request, parent and children, USD at list prices; `report.children`, one plan's children | `utils/ledger/costs.py`, `childcost.py` |
| Notes | `pl_notes` keeps many kinds of points (`mr.merged`, `order.sent`, `proof.test`, `child.comment`...); no tool reads them by plan | `utils/ledger/store.py` |
| Reviews | `ledger.annotate` keeps a judgment (a label, a score, one line), marked as the model's; nothing asks for one: `pl_annotations` has 0 rows | `mcp/actions/ledger.py` |

## The design
A new block `lookback`, of read actions only: no form, no gate, and it changes no plan and no record. Each answer
is short plain text, and each fact says where it came from: the ledger, the memory, git or GitHub.

### 1. A plan's story: `lookback.plan {plan}`
One answer per plan, by its number: title and what; each revision and when it was approved; each step with its
commit and the verify that proved it (green or red, how many tests); the behaviours; each child with its model,
rounds, pull request and state; each pull request merged; the close (delivered, abandoned) and its summary; the
refusals; the time from approval to close. It reads the ledger and the memory together, the newest row first; a
plan in neither says so plainly and names its store folder `P<plan>-...`.

### 2. The trace: `lookback.trace {sha}` or `{path, line}`
A commit (or the commit that last changed a line, by `git blame` in the clone) leads to its plan, in this order:
`rec_commits` of the ledger, then of the memory; then git: the merge commit that brought it into main ("of plan P",
or a child's branch `orch/p<plan>/<name>`); then the child's "#N name: " and the title of issue #N on GitHub. The
answer is the plan's one-line story and which link found it, or that none did.

### 3. Notes and reviews: `lookback.notes {plan}`, and a review at the close
The notes kept for the plan, grouped by kind, each in one line (who said what to whom, when), never the raw JSON.
A review is the model's short judgment of a closed plan (what went well, what was refused, what was found), kept with
`ledger.annotate` (unit `plan`, marked as the model's, read by no gate). The user chooses when one is written.

### 4. Cost by plan: `lookback.cost {plan}`
The parent's tokens by type and the USD of each child, with their sum; the same numbers as the cost page, from the
same code (`utils/ledger/costs.py`, `childcost.py`): one owner, never a second sum.

### 5. Docs and a skill
A skill `lookback` (when to use each action, with an example answer); `map.md` and `12-ledger.md` say what is done.

## The order of work
1 a plan's story (with the reader of the ledger and the memory together), 2 the trace, 3 notes and reviews, 4 cost
by plan, 5 docs and the skill. Each step is one plan, green on its own.
1. **Story**: the reader over the ledger and the memory, `lookback.plan`, its answer capped in length.
2. **Trace**: `lookback.trace` by sha or by a file's line, the four links in order.
3. **Notes and reviews**: `lookback.notes`; the review as the user chooses.
4. **Cost**: `lookback.cost`, from the cost code there is.
5. **Docs**: the skill `lookback`, `map.md`, `12-ledger.md`.

## Risks
- The ledger and the memory can disagree (a copy older than the ledger): the newest row is taken and the source is
  named.
- The memory is not whole: a plan of another session is found only once its copy is joined; the answer says so and
  names the copy, it never guesses.
- A long plan's story could be very long: the answer is capped, and says how to read the rest with `db_query`.
- `git blame` needs the clone: a trace by a file's line works only in a clone; a trace by sha works with GitHub too.
- A review is the model's judgment, not a fact: it is marked as the model's and no gate reads it, as today.

## For the user to decide
1. Agree on this order of work, or name another.
2. A new block `lookback` (recommended), or new actions in the blocks `ledger` and `report`.
3. Reviews: the close asks the model for one short review of each plan (recommended), or only when the user asks, or
   none.
4. A plan in neither the ledger nor the memory: the answer names the copy and its download call (recommended), or
   the harness downloads and joins it by itself, or it only says so.
5. The answers: text in the chat (recommended), or also a page, as the cost page is.

**Decided (2026-11-30, the user's answers in the form):** the order of work as written; a new block `lookback`; a
review at every close; a plan in neither the ledger nor the memory names its copy and its download call; text in the
chat. A sixth choice came from the user's question how plans of many sessions are told apart: each ledger numbers its
plans from 1, so a plan's desk id is the key that never clashes, and a plan the form approves takes the next number after
the highest plan folder the store shows. The user then asked for one plan of all five steps with real checks, not one
plan per step.

**Built (plan 188):** the five steps in one plan, each step green on its own: plan numbers carry on from the store
(`utils/ledger/storeplans.py`, the hook keeping the plan folders and copies a store search shows); `lookback.plan`
(`utils/ledger/story.py`); `lookback.trace` (`utils/ledger/trace.py`); `lookback.notes` and the review at every close
(`utils/ledger/plannotes.py`); `lookback.cost` (`utils/ledger/plancost.py`); the skill `lookback`.
