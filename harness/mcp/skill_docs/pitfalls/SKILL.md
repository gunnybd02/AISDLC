---
name: pitfalls
description: Common traps in this repository and the move for each - a call the hook blocks, a path read from the wrong folder, a long verify, a test that pins a skill's words, a file added to an approved plan, a turn that will not end, the many names of one project.
---
# Pitfalls
What you see, why, and what to do. Read it when a call is blocked, before a change that touches skills, or when a run takes long.

## A call is blocked
| You see | Why | Do |
|---|---|---|
| `git run by another program`, for a shell line, a plan point or a pattern | the word git sits inside text that a program is fed | write "a push" or "the branch"; search with the Grep tool; commit only with `plan_write.step_done`; other git work goes through `git_write.run(repo=..., args=[...])` |
| `<path> is not a file of plan ...` with a path under `/home/user` | a relative path is read from another folder | write the absolute path of the plan's clone (`/root/.harness/...`) |
| `.claude/state/` is refused | the harness's data is closed to every tool | `ledger_read.db_query(sql="SELECT ...")` |
| a lone `sleep` is blocked | a foreground wait | run it in the background, or wait on a condition |
| a script, a loop or a heredoc asks the user | the reader cannot see it whole | one plain command; change files with Edit and Write |
| the shell door answers `no session: the harness has not seen this session's prompt yet` | the shell door has no session of its own | use the tool `mcp__harness__code` (in Claude Code on the web it is a deferred tool: load it with ToolSearch first) |
| `read the documents of this work before you present a plan` | the skills and the home clone's `CLAUDE.md` are read once per epoch | read them again (`code(skill="work")`, `code(skill="harness-dev")`, a Read of the `CLAUDE.md`), then present |

## Verify takes long
- The whole suite, run alone on 4 cores, takes about 2.5 minutes. Never run two at once (a shell verify and `verify_write.run`, or two shells): on 4 cores each takes far longer.
- `verify_write.run(plan=...)` starts the run in a process of its own and answers that it runs. Call it again later, and change no file meanwhile: a change starts the run again. Wait with a background sleep, not with many calls.
- Run only the tier you need: `python3 harness/tests/parallel.py --tier unit` for a lane; add `seam,flow` for the parent; CI runs all. The `guard` tier (nets) is for a change to a net or to `docs/architecture.md`. A module sets `TIER = "..."`, or takes the tier of its folder.
- CI also builds the release (the copy a session runs) from the checkout and runs its doctor and the `flow` tier on it, so a green `tests` check means the built copy works: merge it, and the machine takes it (`plan_write.merge` does).
- While a session is active a light watcher looks at main every `HARNESS_WATCH_SECONDS` (240) and, when main is new and fit, builds its release as `next`; it never puts it in force. Why it took nothing, and what waits as next: `anchor.py cli live status`. An author check needs the file `state/trusted-authors` on the machine (one email a line; no file, no check).
- An answer over 8000 characters is cut: print only the lines that start with `FAIL:` or `ERROR:`.
- `tests/e2e/test_outsource_live.py` calls an outside endpoint when `OPENROUTERKEY1` is set, and fails where the network is closed. That is the environment, not your change: run `anchor.py cli verify -- env -u OPENROUTERKEY1 python3 harness/tests/parallel.py` so those tests skip.

## A skill's words are pinned by tests
Tests under `harness/tests/nets/test_handover_*.py` and `harness/tests/mcp/test_library.py` read skill texts and assert their sentences. Change a sentence and an assertion goes red.
1. Before the edit, search `harness/tests` for a distinctive phrase of the sentence (the Grep tool).
2. Name those test files in the plan and change each assertion in the same step. Never delete the test: the `doctext` net counts them.

## One more file in an approved plan
A new step or unit is `plan_revise` and a new form. One more file or test needs no new form: `cli behaviors add <id> --what ... --how ... --why ... --test <file>`, then `cli add file <path> --behavior <id> --why "<why>"` (the `work` skill, part 3). A light plan has no behavior yet, so add one first.

## The turn will not end
The end of a turn is held while:
- a code file of the plan changed since the last green verify: verify again;
- a backup is due: `code(skill="store")`. Call `ledger_write.export(reason="turn-end")` when no copy exists, make the one Drive call the harness names, and call `get_session` once with no session id when it asks for the sessions index. With no Drive tool, tell the user the copy was not uploaded.

## Names
One project, several names: the repository `gunnybd02/AISDLC` (also written aisdlc or AI-SDLC); its home clone `~/.harness` (`/root/.harness` in the cloud), where every plan runs; and the Drive folder `AISDLC`, which only stores the ledger backups and holds no code. A fresh clone elsewhere is for reading.
