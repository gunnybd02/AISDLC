---
name: lookback
description: Look back at what was done - what was built PR by PR (the handover, from merged pull requests), a plan's story, why a line of code is here (trace a commit to its plan), a plan's notes and reviews, what a plan cost; reads the ledger, the memory and GitHub, and names the Drive copy of a plan in neither.
---
# Look-back
The ledger records every step of every plan by itself. Look-back reads it back in plain answers, with no SQL, no plan
and no form (`lookback-design.md`, plan 187; built in plan 188). Its actions only read: each answer is short text
and says where its facts came from (the ledger, the memory, the clone's history, GitHub).

| Question | Call |
|---|---|
| What was built? | `run("lookback", "built", {"since": 412})`, or `{"last": 10}`, or `{"repo": "owner/name"}` |
| What did plan N do? | `run("lookback", "plan", {"plan": 185})`, or `{"id": "pd-mx2n7y3m-cb7058"}` |
| Why is this code here? | `run("lookback", "trace", {"sha": "f46f4c9"})`, or `{"path": "harness/x.py", "line": 12}` |
| What did we learn? | `run("lookback", "notes", {"plan": 186})` |
| What did it cost? | `run("lookback", "cost", {"plan": 186})` |

## built: what was built, PR by PR (plan 230)
The handover. GitHub's merged pull requests, newest first, in one call: each one's number, the day it merged, its plan
(from its branch, else its title), its title and the part of its description under `## What changed` (else its first
lines). `since` is the lowest PR number told, `last` how many (20 by default), `repo` an owner/name or a URL (the
harness's own by default). `.claude/docs/handover.md` holds the history up to #411 and no longer grows; from #412 on,
each pull request's own description is the record, so write it with a `## What changed` part. A GitHub that cannot be
read is said in the answer.

## A plan's name
Each session's ledger numbers its plans from 1, so a number is that ledger's. A plan's desk id
(`pd-<time in ms, base 36>-<6 hex>`) is shared by no two sessions: it is the key, and sorting desk ids sorts plans by
time. A plan the form approves takes the next number after the highest the ledger or the store holds: the hook keeps
each plan folder (`P<n>-...`) a Drive search under the store shows (`utils/ledger/storeplans.py`). In a ledger that has
approved no plan yet, `plan_present` names that one search before the form: make it. A child's card plan keeps its own
ledger's count.

## plan: a plan's story
By number or desk id, from the ledger first, then the memory (the copies joined into it): the title, each revision and
its approval, where it is now, the close, its steps and commits, its verify runs, its behaviours, each child with its
last state and whether its own record is in the memory, the pull requests merged, the refusals. A later revision's id
names its plan (`id 180 is revision 2 of plan 179`). The same number in other sessions' records is listed by desk id:
ask again with `{id}`. Two sessions can take one number: by number, the answer also names another session's store
folder of it (`Another session's plan 191 is in the store, folder P191-...`) with its copy to download or its search
(plan 192). A story is cut at 40 lines; read the rest with `ledger.db_query`.

```text
Plan 185 "Forget tells the child to stop" (pd-mx2n7y3m-cb7058), read from the ledger
1 revision: rev 1 approved 2026-11-30 02:25 (id 185)
Now: delivered 2026-11-30 02:30, 6 minutes after its approval
Steps (2): Forget tells the child to stop; Say forget stops the child
Commits (2): f46f4c986b34, 4b8989c54edc
Verify: 2 runs, 2 green, 0 red; the last green 2026-11-30 02:29
Merged: #380 Forget tells the child to stop (gunnybd02/AISDLC)
```

**A record not here.** A child whose own record is not in the memory, or a plan in neither the ledger nor the memory:
the answer names its copy in the store with its `download_file_content` call, and the harness expects that download, so
the hook joins it into the memory (you see one line, never the bytes); then ask again. When no copy is known, the answer
names the store search to make first; the hook keeps the folders and copies it shows. Nothing is fetched by itself.

## A new session: reading an old plan from the store
A new session's ledger holds none of the old plans, so its story comes from the store. Four steps, in this order:

1. **Plan folder search.** Ask `lookback.plan` first: it names the store search of the plan folders (`P<n>-<title>/`,
   newest first). Make exactly the search the answer names; the hook keeps the folders it shows.
2. **Copy search.** Ask again: it names the search of the plan's folder, `'<plan folder id>' in parents`, with
   `orderBy: modifiedTime desc`, so the newest copies, the close copy among them, come first. Copies end in `.db.xz`
   (`.db.gz` before plan 134). A child's copies sit in its own folder under the plan folder. Until that newest-first
   search is seen, the answer names it again rather than an older copy kept from another search (plan 192).
3. **Download.** Call `download_file_content` with the id of each copy you need. The hook joins it into the memory;
   you see one line, never the bytes.
4. **Then lookback.plan again.** `run("lookback", "plan", {"plan": <n>})`, or `{"id": "<desk id>"}`. The story now
   reads the joined copy.

Only a copy you download is read. A copy that is not joined yet is not in the answer: the answer names it again.

## trace: why this code is here
A commit (any unique prefix), or the commit that last changed a file's line, led to its plan, in order: its commit in the
ledger, then in the memory; the merge that brought it into main (a plan's `Merge pull request #N of plan P`, a child's
`Merge <name> (pull request #N)` through its merge note, GitHub's `... from owner/orch/p<P>/...`); then a child's subject
`#N name: ` and the title `[p<P>] ...` of issue #N. `repo` is a repository URL (its clone is found by URL) or a folder; the
harness's own clone by default. The answer names the link that found it, and the call for the plan's story.

## notes: what was learned
A plan's notes by kind, a few words each: merges, orders sent, child comments, child costs, CI results, tests kept,
copies uploaded (the notes its session kept from its approval to its end, and its merges). The harness's own kinds are
counted, not shown. Then its reviews.

**Reviews.** Every close answer (`plan.merge`, the close form, `orchestra close`) ends with a `Review:` line: write one
short review of the plan from what you saw, with the call it gives:
`run("ledger", "annotate", {"unit": "plan", "ref": "<desk id>", "name": "review", "identifier": "plan-<n>", "label": "went well", "score": 0.9, "explanation": "<one line>"})`.
The label is one of went well, mixed, went badly; the score a number from 0 to 1. A review is your judgment: it is
marked as the model's, and no gate reads it.

## cost: what it cost
The plan's own session's tokens by type and USD at list prices, each child's USD (the platform's record of its session
first, else its last handback's Usage line), and the sum: the cost page's numbers (`report.mr_cost`), from the same code.

## Limits
- A number is one ledger's: in a new session ask by desk id, or the answer lists the plans of that number.
- The memory holds only the copies joined: a plan of another session is found once its copy is joined.
- The ledger and the memory can disagree: the ledger's row comes first, and the answer names its source.
- A trace by a file's line needs the clone; a trace by sha reads GitHub only for a child's issue.
