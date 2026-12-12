---
name: report
description: Write the MR cost page of a time range in one call, run report mr_cost with from and to, read GitHub's merged pull requests or the memory joined from Drive copies, and publish the page to the artifact with get_artifact and publish_files of index.html only; the children page of a plan; the inputs of report analyze (a full project report is the skill fullreport).
---
# Report
One call writes the MR cost page: `report_write.mr_cost(**{"from": "2026-11-01", "to": "2026-11-26"})` (`from` is a Python word, so it goes in a dict). It needs no
plan and asks no model: it reads rows and adds numbers, fills the page from the template, and writes the page and its
data. The answer gives the totals and the calls that publish the page.

## Inputs
| Input | Meaning |
|---|---|
| `from`, `to` | A UTC day (`2026-11-26`) or an ISO time (`2026-11-26T08:30:00Z`). `to` as a day takes its whole day. None of them means all time. A reversed range (`from` after `to`) is refused. |
| `memory` | `true` reads, read only, the memory that `ledger.join` made from Drive copies, never the live ledger. Default: the live ledger. |
| `slug` | The artifact to update. Give it to the call; never keep it in a file. None: the answer says how to publish a new artifact. |
| `repo` | `owner/name` of the repository whose merged pull requests are read; else the origin of `into`. |
| `into` | The folder to write into; default the working folder. |
| `copies` | `{"97/copyfill": {tokens, toolCalls}}`: a child's usage, given once and kept, for a child whose handback has no `Usage:` line. |

## What it reads
- **GitHub first.** With the live ledger it reads the repository's merged pull requests from GitHub and keeps each once
  in the ledger. A GitHub that cannot be read is said in the answer, and the page is made from the ledger.
- **Parent and child.** A parent's tokens and tool calls count only when spent in the range. A child's platform record
  is spread over the time it worked (from each running, rejected or answered row of its story to the next row: its
  handback or question, at the time GitHub gives the comment, when the doorbell heard it; else the parent's check), cut
  at midnight UTC: each day and the range take their part, so a child working across midnight counts on both days. A
  child with no working time counts whole on the day its story began. A plan's own cost counts once, on its last MR.

## Joining Drive copies in a new session
A new session's ledger is empty. To report on the work of older sessions, join their copies first:
1. Download the ledger copies from the store folder with the Drive tool (`code(skill="store")` says how).
2. `ledger_write.join(files=[...])` adds their rows to the memory beside the ledger.
3. `report_write.mr_cost(**{"from": ..., "to": ...}, memory=True)` reads that memory. With no memory yet it is
   refused and says to join first.

## Publish
The answer holds the two calls. Make them as given:
1. `mcp__claude-artifacts__get_artifact` with the `slug` (to learn the live version).
2. `mcp__claude-artifacts__publish_files` with the `slug`, that `base_version` and `files` of **`index.html` only**.

Send `index.html` and nothing else: the artifact keeps its own `assets/gate.js`, the password gate the page loads, and
a republish that names only `index.html` leaves it in place. With no slug a new artifact has no password gate until its
own `assets/gate.js` is added.

## Children of a plan
`report_write.children(plan=136)` writes the page of one plan's children: `.harness-export/report/children.html`
and its data `children.json` of the working folder. One row per child (name, model, last state, rounds, first and last
time in UTC, working minutes, USD), then each child's story rows in order. It reads the plan's story, working time and
cost from the ledger and writes nothing there. A plan with no children is refused, naming its number.
The answer gives the totals (children, USD, working minutes) and the publish calls: `slug` and `into` work as for
`mr_cost`, and the page goes up as `index.html` only.

## A project report (plans 227, 229)
The whole way, from loading the Drive store to the published page, is the skill `fullreport`
(`code(skill="fullreport")`): `report_write.load()` until it says every copy is loaded, then
`report_write.analyze()`, which writes the project page and answers the core results and the publish calls.
Write no script of your own to count the history or the calls. The inputs of analyze:

| Input | Meaning |
|---|---|
| `repo`, `branch` | A clone's folder (default: the harness's own) and the branch whose merges count (default `main`). A shallow clone is deepened first. |
| `skipPlans`, `skipPrs`, `skipPaths` | More to leave out: plan numbers, PR numbers, path prefixes. The live tests' files (`orch-probe/`, `.harness/`) and PRs left with no file are left out by themselves. |
| `sessions` | How many sessions the tool table lists, most calls first (default 20). |
| `slug`, `into` | As for `mr_cost`. |

The numbers: PRs and features (a plan's PRs together; a PR with no plan number is its own), files and commits per PR
and per code feature (median, p90, max), each file role's share (core, wiring, gate, tests, docs, handover), the 10
most touched files, the median per week; the tool calls per session, tool and day with the refused and asked counts;
the store's copies by kind, loaded, this session's own and missing.
