# Removing the locked-test way: a design (plan 136)

**Status: a proposal for the user to agree on. Plan 136 removes nothing.** Each removal step below is its own plan,
approved in its own form. **Step 1 is done (plan 140, the user's word "go, step 1"); steps 2 and 3 are done in plans
141 and 147 as children (the user's words "go, steps 2 and 3 with children" and "go, next plan: fix tickets then step 3
with a child"); step 4 is done in plan 149 (the user's word "Go"): the locked-test way is removed.**

## What the locked-test way is
Before plan 96 the parent wrote each child's acceptance tests itself, as files named in the card's `acTests`, and
locked them: `run("orchestra", "lock", {})` kept their text and hash in the parent's ledger (`pl_notes` of kind
`lock.file`, the hashes in the ticket's `lock`) and deleted the parent's copies. The child's start commit added them
to its branch, the child could never change them, and the parent's check ran its own copy on the child's branch.

## Why remove it
- The user chose the new way on 2026-11-24, after plan 95: each child writes its own tests and names one for each
  AC (`utils/orchestra/proof.py`). Plans 96 to 107 proved it, and every plan since used it. The last card that named
  `acTests` was in plan 95 (the ledger's plan revisions hold none after it).
- The old way still costs: about 50 files name it (17 code and doc files, 16 test files, and docs), and every change
  to the check, the brief, the issue or the start commit must keep two paths.
- Two paths in a guard are two places for a mistake.

## What replaces it
| The old way | The way now |
|---|---|
| the parent writes `acTests` and locks them | the child writes its tests; `cli add test <file> --behavior AC<n>` names the test of each AC |
| the check runs the parent's own copy | the check keeps each AC's tests (text and hash) in the parent's ledger (`proof.keep`), names every older test the child changed (`proof.older`), runs them |
| a child cannot touch a locked test (`grants.py`, `child.drifted`) | the card is the limit (plan 120): a code file outside `change` is refused to the child and named red by the check (`proof.outside`) |
| the start commit adds the locked tests | the start commit is empty |

## The files
Code and docs that hold the old way, and what each becomes. A line marked **keep** only looks locked.

| File | The old way there | After |
|---|---|---|
| `utils/orchestra/locked.py` | `lock`, `clear`, `locked_files`, `texts`, `changed`, `unlocked`; keys `LOCK`, `FILE` | deleted; `in_unit` and `on_origin` (used by draft and register) move to `utils/orchestra/fetch.py` |
| `mcp/actions/orchestra.py` | the `lock` action; tickets locks first; spawn refuses an unlocked card and passes `locks` | the action removed; tickets opens issues only; spawn starts by the child's issue |
| `utils/orchestra/card.py` | `acTests` in `PATHS` and its checks (files only, never a change path) | a card naming `acTests` is refused at `plan_present`, with the way now in the reason |
| `utils/orchestra/brief.py` | the locked-test sentences and `locks` in the card block | one wording: the child writes its tests |
| `utils/orchestra/cardsync.py` | `locks` in a changed card | removed |
| `utils/orchestra/child.py` | `lockedTests`, `drifted`, `drift_reason`; the first AC test may be a locked one | removed; the AC's test is the card's first test |
| `utils/orchestra/work.py` | take and push refuse a drifted locked test | removed |
| `utils/orchestra/draft.py` | the start commit adds the locked tests; `ticket[LOCK]` marks a registered plan | the start commit is always empty; registration is read from the issues only (**keep** the issue test) |
| `utils/orchestra/issues.py` | the `acTests` field of the issue block and its CSV column; tickets refuses unlocked tests | new issues hold no `acTests`; an old issue that holds the field is still read |
| `utils/orchestra/register.py` | the `acTests` field it compares | removed from new briefs; an old brief's field is ignored |
| `utils/orchestra/review.py` | the check's own-copy branch (`locked.texts`, `locked.changed`, the rerun of `acTests`) | only the proof branch is left |
| `utils/orchestra/proof.py`, `land.py` | `acTests` counted among a card's own files | removed from the lists |
| `utils/plan/grants.py`, `utils/plan/files.py` | the door refuses a locked test; `lockedTests` is no free test | removed; `freeTests` stays |
| `utils/plan/render.py` | form 1 says "acceptance tests (locked)" | removed |
| `utils/shapes.py` | `Card.acTests` | removed |
| `gear/rules/actions.json` | the spawn rule says "with locked tests" | the wording follows the code |
| skills `orchestrate`, `work`; docs `system.md`, `05b-orchestra-cloud.md` | the old way described beside the new | the new way only; the handover keeps the history |
| `utils/plan/verify_lock.py` | **keep**: a file lock for verify, not a locked test | unchanged |

Tests: `tests/utils/test_locked.py` is deleted; 15 other test files lose their locked cases (`test_child`,
`test_draft`, `test_review`, `test_work`, `test_issues`, `test_register`, `test_crew`, `test_doorbell`, `test_grant`,
`test_land`, `test_render`, `test_cardsync`, `test_proof`, `test_cli_wire`, `test_library`); `tests/e2e/test_drill.py`
names `tests` in place of `acTests`. The `tests/e2e/*_ac.py` files say "(locked)" only in their docstring: they test
other things and stay.

## Old data stays readable
The store only grows, and older ledger copies, tickets and issues hold `acTests`, `lock` and `lock.file` notes.
- Readers of old data (the cost report, `ledger.join`, the doorbell on an old plan) never need the locked fields.
- No table or column is dropped: the `lock.file` notes stay as rows of old copies.
- An old issue block that holds `acTests` is still parsed (the field is ignored), so the format stays
  `harness-issue/1`.

## The order of removal
Each step is one plan, green on its own, so a half-done removal never breaks a running child.
1. **Refuse new `acTests`** (small, one session): `card.py` refuses the key with the way now; form 1 and the
   skills drop the old way. Nothing else changes, so a plan already open keeps working. Done in plan 140:
   `card.card_problems` refuses a non-empty `acTests` and names the way now (an empty list passes); the orchestrate
   and work skills teach only the way now. Form 1's line for an old card's `acTests` stays until step 3.
2. **The parent's side** (a child, gate: the orchestra's check): the `lock` action, tickets' lock step, spawn's lock
   check, the own-copy branch of `review.check`, `locked.py` deleted (two helpers moved to `fetch.py`). Done in plan
   141 by `lockparent` (#322); `locked.py` stayed as a re-export of the two helpers until step 3 deleted it.
3. **The child's side** (a child, gate: the write guard): brief, `child.py`, `work.py`, `grants.py`, `files.py`,
   `register.py`, `issues.py`, `draft.py`, `cardsync.py`, `render.py`, `shapes.py`. Done in two parts: plan 141's
   `lockshape` (the card's shape: `shapes.py`, `card.py`, `land.py`, `proof.py`; #323), and plan 147's `lockchild`
   (#329: no `lockedTests`, no drift check, the door `in_scope`, register and cardsync without the old fields;
   `locked.py` deleted). Plan 141's own `lockchild` could not register (its issue named an older revision than its
   ticket) and was stopped; plan 147's `ticketsync` (#328) fixed tickets first.
4. **Docs**: `system.md`, `05b-orchestra-cloud.md`, the handover. Done in plan 149: `system.md`,
   `05b-orchestra-cloud.md` and `map.md` describe only the way now; dated history stays, with a note where a later
   change replaced it.

Steps 2 and 3 change different files and can run as two children of one plan, after step 1 is merged and live.
Plan 141 does so. Its check named the files under a card's folder path outside the card (`proof.outside` compared
exact paths); the parent's own step fixed it there: the check matches a card's paths with `files.matches`, as the door.

## Risks
- A child spawned before step 3 still runs its own release; steps 2 and 3 only remove paths no new card can reach
  after step 1.
- `draft.unwatched` reads `ticket[LOCK]` to know a plan is registered: step 3 must read the issues alone, or a child
  could be recorded as started before its draft is watched.
- The check is a gate: the parent reads the code of steps 2 and 3 before accepting them.

## For the user to decide
1. Agree on this order, or name another.
2. Step 1 alone first (recommended), or steps 1 to 3 in one plan with children.
