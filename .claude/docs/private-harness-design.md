# Children of other repositories with a private harness: a design (plan 164)

**Status: a proposal for the user to agree on. Plan 164 writes no code.** Each step of the order below is its own
plan, approved in its own form. The specs and `system.md` stay the source of truth; this file says how the harness
gets there. The facts below are read from the code at main 769a192 and from the run of plan 163.

## What happened (plan 163, 2026-11-29)
Plan 163 was a live test of one Haiku child, `thanks`, in aegis (issue #7, its draft #9, the control pull request #8,
all in aegis). Its session's only repository was aegis. The environment's setup script stopped at its first line
that reaches GitHub, the clone of the harness:

```text
git clone -q --depth 1 https://github.com/gunnybd02/AISDLC "$HOME/.harness"
fatal: could not read Username for 'https://github.com': No such device or address   (exit 128)
```

The platform answered "Setup script failed", not recoverable: the session never started, and nothing of the child's
work exists. Plan 163 forgot the child, skipped its own README step and closed without the child's database (the
user's Allow).

**Why.** AISDLC is private since about plan 106 (2026-11-24, the user's word), and aegis is public. A cloud session
gets credentials only for its own repositories, the ones chosen when it starts; the account's link to GitHub does not
reach further. The setup script runs before Claude starts, so it cannot attach a repository, and it cannot read the
environment's secrets. So a session whose only repository is not AISDLC cannot clone the private harness.

**Why nothing showed it before.** The ledger's plans with children:

| When | The children's repository | Plans | The clone of AISDLC in the setup |
|---|---|---|---|
| 2026-11-19 to 11-21 | AISDLC (unit `probe`) | 13 | works |
| 2026-11-23, 01:04 to 09:09 | Aegis (plans 71, 75, 76) | 3 | works: AISDLC was still public |
| 2026-11-23 15:36 to 11-29 | AISDLC (unit `harness`) | 39 | works: AISDLC is the child's own repository |
| 2026-11-29 07:31 | aegis (plan 163) | 1 | fails |

Every child since AISDLC became private was a child of AISDLC itself. Plan 163 was the first child of another
repository since then: with AISDLC private, every such child fails the same way.

## What exists today
| Piece | Today | Where |
|---|---|---|
| A child's repository | the card's unit repository, the one `source_url` of `create_session` | `mcp/actions/orchestra.py` (`Spawn`, `source_url`), `utils/orchestra/brief.py` (`create_call`) |
| The harness in a child | the environment's setup script clones AISDLC into `~/.harness` and runs `install.py` (hooks and the MCP server, loaded when the session starts) | the Default environment, the user's own settings |
| Where `take` works | the repository that holds the session's folder (`top(os.getcwd())`); a card of `.claude/` files moves to the home's clone | `utils/orchestra/work.py` (`take`), `utils/orchestra/register.py` (`check`) |
| A clone found by URL | the current folder's clone, the home's clone, the current folder's direct subfolders | `utils/plan/home.py` (`clone_of`) |
| A repository attached mid-session | `add_repo {owner, repo, access}` gives the session credentials and a clone command; `register_repo_root` loads the clone's documents | the platform's tools; this session attached aegis that way on 2026-11-21 |

## The limits
- A session starts with one repository: `create_session` takes one `source_url`.
- A session holds credentials only for its own repositories; the setup script cannot reach a private one that is not.
- The hooks and the MCP server load when the session starts, so the harness must be installed by the setup script.
  A harness installed later would leave the child ungated until a restart.

## Options
| | Option | For | Against |
|---|---|---|---|
| **A** | The child starts on the harness's repository (AISDLC) and attaches its unit's repository with `add_repo` (push) at `take` | the setup installs the harness as for every harness child; AISDLC stays private | not proven: `add_repo` in a child nobody watches may ask for a confirmation; `take` gets one more step |
| B | A public repository holding only the harness's release | children unchanged | the harness's code becomes public, which the user does not want |
| C | The setup skips a failed clone; the child installs the harness later (from the Drive store) | no new tool | the child runs ungated until a restart (the limits): refused |
| D | Another environment whose repositories include AISDLC | no harness code | the Default environment offers no such list; whether `create_session` in it gets those credentials is not known; the user keeps two environments |

**Recommended: A.** It keeps AISDLC private and the gates on from the child's first call.

## The design (A)
1. **Spawn.** A card whose unit's repository is not the harness's own opens its session on the harness's repository
   (the home clone's origin) instead; the brief names the unit's repository. A harness child is unchanged.
2. **Take.** Before registration, as the watch of its draft does since plan 106, `take` first answers the
   `add_repo {owner, repo, access: "push"}` call of the unit's repository, then its clone and `register_repo_root`;
   it holds the child until `clone_of` finds the clone. Registration and the card plan then work in that clone, not in
   the session's folder (the harness's).
3. **`clone_of`** also looks in the folders beside the current repository (`/home/user/<name>`, where a cloud session
   clones a repository), so a clone made from `/home/user/AISDLC` is found.
4. **The unit's own documents** (`CLAUDE.md`, `AGENTS.md`) are asked before the card plan, as plan 162 does; the
   session's folder is the harness's, so Claude Code itself loads only the harness's `CLAUDE.md`.
5. **The parent** is unchanged: it holds both repositories, and its check and accept read the child's pull request.

## Unknowns, proven first
- Does `add_repo` with push access work in a child in auto mode, with no person to confirm it?
- Where does the clone land, and does a push through the session's proxy work after it?

Step 1 proves both with one Haiku session that starts on AISDLC: it attaches aegis with `add_repo` (push), clones
it, and runs a dry-run push; its answers are recorded. If it is refused or waits for a person, A is set aside and the
user chooses again.

## Also found in plan 163
- **The store folder's case.** Drive's `title =` search ignores case and answered the old `Aegis` folder (plans 71
  to 76); `layout.placed` compares names exactly, so the harness did not take it and asked to make `aegis`. The user
  chose a new `aegis` folder beside `Aegis`. Fix: match a folder's name without case and take the one Drive shows.
- **Close's word.** `orchestra.close` said "delivered" for plan 163, whose one child was forgotten and whose one step
  was skipped.
- **Both done in plan 171:** `layout.placed` matches the name Drive shows to an asked name without case and keeps it
  under the asked name; `land.close` with no child merged and no step of the parent's own done says the plan "is
  closed with nothing delivered" and keeps it as abandoned. The two folders `Aegis` and `aegis` stay in the store.

## The order of work
1. **Probe** (no code): the Haiku session of the unknowns; its answers go into this file.
2. **Spawn and take** for another repository (the design's parts 1 to 3): one gate child, since it changes spawn and
   take.
3. **Live**: plan 163's card again (aegis `thanks`, Haiku), from its take to the memory join.
4. **Small fixes**: the store folder's case; close's word for a plan with nothing delivered.

## Risks
- A child holds credentials for two repositories: its card still limits what it changes, and its pushes go to its
  unit's branch only, as today.
- A future platform change could make `add_repo` ask a person: the probe shows today's behaviour; take's hold says
  plainly when the clone does not come.
- Each probe or live test costs one cloud session (Haiku, about $0.10 to $0.50).

## For the user to decide
1. Option A (recommended), or another.
2. The probe as its own first step (recommended), or straight to step 2.
3. The store folder's case: match names without case and take the folder Drive shows (recommended), or keep exact names.
4. Close's word for a plan with nothing delivered: say so plainly (recommended), or leave it.

**Decided (2026-11-29, the user's answers in the form):** option A; the probe as its own first step; one store folder
for a repository whatever the case of its name; close says plainly when nothing was delivered.

## Done so far
- **Step 1, the probe (plan 165, `addrepo` #366, Haiku):** a child that starts on AISDLC started well (its setup
  restored the saved setup of 2026-11-24 02:45 and the harness was in place from its first prompt). Its one call
  `add_repo {owner: "gunnybd02", repo: "aegis", access: "push"}` was refused by Claude Code's auto-mode classifier,
  not by GitHub and not by a person: "Permission for this action was denied by the Claude Code auto mode classifier.
  Reason: [Unauthorized Access]." The answer names the way to allow it: a permission rule for
  `mcp__claude-code-remote__add_repo` in the user's settings. No person was asked, no clone was made, and nothing of
  aegis changed. The note is `private-harness-probe.md`; the parent compared each quote with the child's own
  transcript before it accepted.

**So option A as designed does not work** in a child in auto mode. As this design said, A is set aside and the user
chooses again. The ways that are left:

| | Way | For | Against |
|---|---|---|---|
| A2 | A: plus an allow rule for `add_repo` that the harness's install writes into each session's settings, and a harness rule that lets only a child's `take` attach its card's repository | keeps AISDLC private; the gates stay on from the first call | a settings change, the user's word; not proven that an allow rule passes the classifier (a second probe); every session of the environment may attach a repository without asking, unless the harness's rule narrows it |
| D | Another environment whose repositories include AISDLC | no harness code | the Default environment offers no such list; not known whether a `create_session` in it gets those credentials |
| B | A public repository holding only the harness's release | children unchanged | the harness's code becomes public, which the user does not want |

Next: the user's choice among these; A2 starts with its own probe, as step 1 did.

**The user chose A2 (2026-11-29).** Its order: 1 the allow rule, 2 its probe, 3 the build (spawn and take for
another repository, the harness's own rule that narrows `add_repo` to a child's take for its card's repository, the
two small fixes), 4 the live test (aegis `thanks` again).

- **A2 step 1, the allow rule (plan 166):** the harness repository's own `.claude/settings.json` allows
  `mcp__claude-code-remote__add_repo`, beside its unchanged hooks: the permission rule that the classifier's refusal
  named. A child opens in its AISDLC checkout and reads these settings, so a child has it from its first prompt.
  Until the build adds the harness's narrowing rule, any session in an AISDLC checkout may attach a repository
  without asking; meanwhile only the user's own sessions and the probe child run. Not proven yet: that an allow rule
  passes the auto-mode classifier. Plan 167, the probe, shows it; if it does not, the rule is removed.
- **A2 step 2, the probe with the rule (plan 167, `addrepo2` #370, Haiku):** refused again, with the same answer as
  step 1, while main and the child's checkout held the rule. The platform's own record of the call reads
  `"non_execution_kind": "automode-blocked"` and `"permission_decision": {"decision": "reject", "reason_type":
  "classifier", "source": "config"}`. So an allow rule in the repository's settings does not pass the auto-mode
  classifier for `add_repo` in a child nobody watches. No person was asked, nothing was attached, aegis is unchanged;
  the note is `private-harness-probe-2.md`, and the parent compared it with the child's transcript before it accepted.

**So A2 does not work either.** The rule of plan 166 does nothing for a child and is taken out by a later plan. The
ways left, for the user to choose:

| | Way | For | Against |
|---|---|---|---|
| E | A plan in another repository runs in the parent session, with no children there (it works today from either door: plans 160 and 163's probes) | no new code, nothing public, the gates on | the parent does that work itself: no parallel children for other repositories |
| B | A public repository holding only the harness's release | children of any repository work as before | the harness's code becomes public |
| P | AISDLC public again, as it was until plan 106 | nothing to build | all of AISDLC becomes public |

**Then (plan 169).** The user chose to focus on the sessions they guide, and to leave children of other
repositories for later (the subagent-lanes design, plan 168, is paused). A session the user guides starts on
AISDLC, where its harness runs, and attaches another repository only with the user's own Allow: `add_repo` is the
rule `repo.attach` (`gear/translate/repos.py`), asked each time. The allow rule of plan 166 is out of
`.claude/settings.json`: it did nothing for children and it skipped Claude Code's own prompt.
