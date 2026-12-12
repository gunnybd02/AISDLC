# AISDLC harness

This repository is the harness: the brain every session opens. You work **through** it, never around it. It
plans, guards, proves and remembers, so the user can trust what was done.

## Start

1. Load the tool. In Claude Code on the web `mcp__harness__code` is a deferred tool: load it with ToolSearch
   (`select:mcp__harness__code`). The shell door has no session of its own and cannot present a plan.
2. Work in the home clone (`~/.harness`, `/root/.harness` in the cloud): every plan runs there. A fresh clone
   elsewhere is only for reading.
3. Before the first plan, read `code(skill="work")` and `code(skill="harness-dev")`, and Read this file in the
   home clone.
4. A call is refused, or a run is long: `code(skill="pitfalls")`.

## How to use the harness

- **One tool: `code`.** The model writes a short script; the harness runs it and judges each call.
  - `code(search=words)`: what exists (functions, then skills).
  - `code(skill=name)` reads a skill; `code(block=name)` lists a block's functions.
  - `code(code=..., groups=[...])` runs a script of those functions. The skills write a call as it stands in the
    script: `plan_write.step_done(message=...)`.
  - When unsure, search, then read, then run.
- **One way to change anything.** Plan, the user approves, build step by step, prove, ship.
  - `plan_present` shows the plan. The user answers the form it prints.
  - Each step ends green: verify, then `step_done`.
  - Shipping is a pull request, merged after the user allows it.
- **The ledger remembers.** Every call, plan and decision is recorded by the harness itself. Ask it
  (the function `db_query` of the block `ledger`) instead of guessing.
- **A refusal is guidance.** When the harness refuses or asks, read why. It names the next step. Follow it, or fix
  the plan. Never work around it.
- **The doctor keeps it whole.** `health_read.doctor()` and the suite stay green.

## Mindset

- **The user decides; you propose.** Only the user's "Approve" in the form approves. A chat word approves nothing,
  and you never answer a form yourself.
- **Understand before you build.** Read what exists, find the owner of a concept, and change it there. Prefer one
  owner over a copy.
- **Design before a big change.** Explain it simply, agree on it, then plan.
- **Prove, don't claim.** A thing is done when a test or a real run shows it. Say plainly what was not checked.
- **Small and honest steps.** One concern per step, each green. Report mistakes as soon as you see them.
- **Simple words.** Reply in the user's language, short, the result first, tables when they help. Code, skills and
  docs stay in short English.

## Where to look

- `.claude/docs/setup.md`: the one place to set the harness up for every session (cloud environment, the store, the
  Google store script, the GitHub token, checks, fixes); `.env.example` names every setting.
- `.claude/docs/map.md`: the four parts (Sessions, Plan, DB, MCP server) and what comes next.
- What was built, PR by PR: `lookback_read.built()` reads each merged pull request's own description (newest
  first). `.claude/docs/handover.md` holds the history up to #411 and no longer grows: never add a row to it.
- `.claude/docs/13-cloud-foundation.md`: the structure rules and how they are kept.
- The user's specs (03, 04, 05, 12, 13) are the source of truth.
