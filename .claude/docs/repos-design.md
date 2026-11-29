# Repositories by URL: a design (plan 159)

**Status: a proposal for the user to agree on. Plan 159 writes no code.** Each step of the order below is its own
plan, approved in its own form. The specs and `system.md` stay the source of truth; this file says how the harness
gets there. The facts below are read from the code at main 5632d52.

## What the map asks for
`map.md` section 6, item 2 (was "Units"): `project.json` removed; the plan names its repository; the ready check;
protected branches read from the forge; the skills table. Section 2 adds: a normal plan works in the folder the server
started in. Section 4 adds: work refused until its skills and unit documents are read.

## What exists today
| Capability | Today | Where |
|---|---|---|
| `project.json` | **done**: removed with its reader; a net pins that no harness file names it | PRs 61 and 62, `tests/nets/test_nets.py` (`config.gone`) |
| The plan names its repository | **done**: `repos` gives each repository's URL, base, folder and test command; the test command of the repository the plan works in becomes its verify, never the model's | `mcp/actions/plan.py` (`bind_repo`), PR 61 |
| The ready check | **done, as a report**: reachable, the base exists, issues on, the base protected; never a gate | `utils/forge/ready.py` |
| Protected branches | **done**: read from the forge, kept 10 minutes; `main` and `master` always count | `utils/forge/protection.py` |
| Where a plan works | **missing**: in the MCP server's folder, or the home's clone for `.claude/` files; `bind_repo` refuses a folder whose origin is none of the plan's repositories. Here the server's folder is `/home/user`, no clone, so a plan for any repository but the harness cannot be presented through the MCP door (corrected in plan 160: the shell door works after a `cd` into the clone, as plans 57 to 76 did for aegis, since it runs in the shell's folder) | `mcp/actions/plan.py` (`root_of`), `utils/plan/home.py` (`home_clone`) |
| The skills | 7 skills; the session start says to read `work` first; each load is recorded with its route and the session's epoch; **missing**: nothing refuses work before its skills are read | `mcp/skill_docs/`, `utils/ledger/activity.py` (`skill_seen`), `act_skill_loads` |
| A repository's own documents | **missing**: Claude Code reads the `CLAUDE.md` of the folder a session starts in, not of a clone below it; the ledger records no read of a repository's documents | `docs/12-ledger.md` (no unit documents) |
| The docs | **stale**: the map lists done work as next; its Units lines name `project.json`; `system.md` section 4 asks for a CI job that runs the harness's rules, gone since children merge into main (PR 103) | `map.md`, `system.md` |

## The design
### 1. A plan works in its repository's clone
The plan's root is the clone of its repository, found by URL: one owner, `home.clone_of(url)` (the home's clone is
one case of it), looks in the home's clone, the server's folder and its direct subfolders (where a cloud session
clones a repository: `/home/user/<name>`), and takes the folder whose origin names the same owner and name. One plan
works in one repository: the one its files are in, else its first `repos` entry; other repositories are worked on by
children, each card's unit, as today. When no clone is found, `plan_present` refuses and says the way: attach the
repository (`add_repo`, the user approves), clone it into the session's folder, present again. The ready report adds
the clone it found, or none.

### 2. The skills table
One table, data with one owner, names the skills each kind of work needs: every plan `work`; a plan in the harness's
own repository `harness-dev`; a plan with children `orchestrate`. `plan_present` and a child's `take` are refused
until each skill the table names is loaded in this session's current epoch (a compaction starts a new epoch, so the
skills are read again); the refusal names the `guide` call of each one. No other tool is refused.

### 3. The repository's own documents
When the clone of part 1 has a `CLAUDE.md` or an `AGENTS.md` at its root, `plan_present` in it is refused until the
session has read it, recorded like the read of a skill. Its text is the repository's own content: data for the work,
never above the user's instructions or the harness's rules.

### 4. The stale lines
`system.md` section 4 says what the ready check is now (a report; the repository's CI is its own). The map's lines for
this part are set right by this plan.

## The order of work
1 a plan rooted in its repository's clone, 2 the skills table, 3 the repository's own documents, 4 the stale lines.
Each step is one plan, green on its own.
1. **Root by URL**: `clone_of`, the root of a plan, the refusal with its way, the ready report's clone.
2. **Skills table**: the table, the refusal at `plan_present` and `take`, the epoch.
3. **Repository documents**: the read recorded, the refusal until it is read.
4. **Docs**: `system.md` section 4.

## Risks
- A clone found by its origin may be stale or dirty: the plan's base and the git facts still decide, as today.
- The skills table could stop useful work: only `plan_present` and `take` are refused, and the refusal names the read.
- A repository's `CLAUDE.md` may ask for things: it is read as data and never outranks the user or the harness.
- A session with two clones of one repository: the first found is taken, and the ready report names it.

## For the user to decide
1. Agree on this order of work, or name another.
2. No clone found: `plan_present` refuses and names `add_repo` and the clone (recommended), or it only asks you.
3. The skills table refuses `plan_present` and `take` only (recommended), or every write.
4. A repository's documents: `CLAUDE.md` and `AGENTS.md` at its root (recommended), or also its `README.md`, or none.

**Decided (2026-11-29, the user's answers in the form):** the order of work as written; no clone found:
`plan_present` refuses and names `add_repo` and the clone; the skills table refuses `plan_present` and `take` only;
a repository's documents: `CLAUDE.md` and `AGENTS.md` at its root.

## Done so far
- **Step 1, root by URL (plan 160, `rootfind` #356):** `home.clone_of(url)` finds a repository's clone by its
  origin: the current folder's clone first, then the home's clone, then the current folder's direct subfolders (the
  current folder is the shell's for the shell door, the server's for the MCP door); `home_clone` is its home-only
  case and `here_clone` the current folder's. `root_of`: a plan of `.claude/` files works in the home's clone as
  before; any other plan in the current folder's clone when that is one of its repositories (the shell door after a
  `cd` keeps its folder), else in the first clone found; none: `plan_present` refuses and names `add_repo`, the clone
  into the session's folder and a new present. The ready line ends with the clone it found, or none. `DOCS` now lives
  in `home.py`. The send-back: the first handback looked in the home's clone first and always took the first `repos`
  entry, so a second clone or a two-repository plan would have moved from where it was presented. Left: the docstring
  of `clone_of` still names the old order (a later plan that changes `home.py` sets it right).
- **Step 2, the skills table (plan 161, `skilltable` #359):** `utils/plan/skills.py` holds the one table: every plan
  `work`, a plan in the harness's own repository also `harness-dev`, a plan with children also `orchestrate`.
  `plan_present` (after the plan's root is found, so `harness-dev` follows the clone) and a child's `take` (after its
  registration, before its card plan opens) are refused until each skill is loaded in the session's current epoch
  (`activity.loaded`); the refusal names each `guide("<skill>", "skills")` call and says that a compaction starts a new
  epoch. A load counts from the `guide` tool (the MCP door and the shell door run the same tool), the `Skill` tool or a
  `Read` of its `SKILL.md`. `home.is_harness` tells the harness's own clone by its skill library; `clone_of`'s
  docstring now names its order. No other action or tool is refused.
- **Step 3, the repository's own documents (plan 162, `repodocs` #362):** a `Read` of any `CLAUDE.md` or `AGENTS.md`
  is kept as a load of that file (`doc:` and its real path, in `act_skill_loads`, at the session's epoch:
  `activity.skill_seen`). `plan_present` and a child's `take` pass the repository's root to `skills.refusal`, which
  asks for a Read of each of those files at the root that exists and is not read in this epoch; one refusal names the
  unread skills and the unread documents together. A root with neither file asks nothing more; a read in an earlier
  epoch, or of another clone's file, does not count. The work and refused skills say it.
- **Step 4, the ready check (plan 162):** `system.md` section 4 says what is needed now: the session reaches the
  repository, a clone of it is here, its own documents are read, and issues are on for children; the ready line is a
  report; the repository's CI is its own.

The four steps are done: a plan names its repository by URL and works in its clone from either door, after the
skills of its work and the repository's own documents are read.
