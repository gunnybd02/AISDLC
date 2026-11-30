"""The handover tests of plan 154 onward (test_handover_plans.py is at the 400-line size limit). A plan's docs step runs
on its control branch, cut before its children merged, so the map's count of blocks and actions is pinned as text (the
code of the branch does not hold the children's actions yet)."""
import json
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


def flat(name: str) -> str:
    """A doc of .claude/docs on one line."""
    return " ".join((HANDOVER.parent / name).read_text(encoding="utf-8").split())


class HandoverSessionsTest(unittest.TestCase):
    def test_s1_docs_handover_plan_154_records_step_2_the_sessions_block(self):
        """s1.docs.handover (plan 154): the design's Done so far, 05b, the map and the handover's row (#339-#341)
        record step 2: cloud.py, the four actions, orchestra on it, the send-back; item 7 keeps step 2 done."""
        design = flat("sessions-design.md")
        for part in ("**Step 2, the sessions block (plan 154, `sesscalls` #340, `orchmove` #341):**",
                     "no file under `utils/sessions/` imports orchestra (a test pins it)",
                     "Seen live: the archive of `orchmove` was given by `sessions.close`"):
            self.assertIn(part, design)
        self.assertIn("**orchestra uses the sessions block**", flat("05b-orchestra-cloud.md"))
        map_ = flat("map.md")
        self.assertIn("The sessions block (plan 154): `utils/sessions/cloud.py` owns the platform's session calls", map_)
        self.assertIn("11 blocks with 61 actions", map_)  # 55 after plan 154; plan 188 counts rejoin, tidy, lookback
        text = read_handover()
        row = text[text.index("| #339-#341 | Plan 154"):].split("\n")[0]
        for part in ("`sesscalls` (Sonnet, #340, $1.60, sent back once)", "an import circle once orchestra used `cloud.py`",
                     "`orchmove` (Sonnet, #341, $1.21, not sent back)", "on main 1194 tests passed", "plan-close copy 198"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 2 (the sessions block, orchestra moved onto it) is done in plan 154", section)

    def test_s1_docs_handover_plan_155_records_step_3_the_turns_origin_and_the_request_rule(self):
        """s1.docs.handover (plan 155): the design's Done so far, 12-ledger, the map and the handover's row (#342-#346)
        record step 3: the origin spans, the rule request.from_peer, the send-back, the live words; item 7 names step 4
        next."""
        design = flat("sessions-design.md")
        for part in ("Step 1 is done (plan 152).** Steps 2 and 3 are done in plans 154 and 155.",
                     "**Step 3, the request rule (plan 155, `turnorigin` #345, `reqrule` #346):**",
                     "a turn with no word the harness can read counts as `peer`",
                     "user, check-in, GitHub and task turns refuse nothing new",
                     "Seen live: a check-in set before the release read `trigger`, a typed turn `user`, a GitHub event "
                     "turn `github`"):
            self.assertIn(part, design)
        ledger = flat("12-ledger.md")
        self.assertIn("Each turn keeps its origin as `origin` spans (plan 155, `utils/ledger/origin.py`)", ledger)
        self.assertIn("`origin` (one word of a turn's origin), `mine` (the id of a scheduled task this session made)",
                      ledger)
        self.assertNotIn("No gate reads the mark yet", ledger)
        map_ = flat("map.md")
        self.assertIn("the rule `request.from_peer` refuses a request action in a turn another session", map_)
        self.assertIn("11 blocks with 61 actions", map_)  # plan 155 adds no action (the count as plan 188 left it)
        text = read_handover()
        row = text[text.index("| #342-#346 | Plan 155"):].split("\n")[0]
        for part in ("`turnorigin` (Sonnet, #345, $1.76, sent back once)", "`reqrule` (Sonnet, #346, $1.30, not sent back)",
                     "its text form missed the live header", "on main 1208 tests passed", "release f215910 went live",
                     "kept its id as `mine` and its turn read `checkin`",
                     "plan-close copy 200"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 3 (each turn's origin and the rule `request.from_peer`) is done in plan 155", section)

    def test_s1_docs_handover_plan_156_records_step_4_the_memory_flow_at_close(self):
        """s1.docs.handover (plan 156): the design's Done so far, 12-ledger, 05b, the map and the handover's row
        (#347-#349) record step 4: the proof first, the memory upgrade found while planning, the join at close, the
        live join; item 7 names step 5 next."""
        design = flat("sessions-design.md")
        for part in ("Steps 2 and 3 are done in plans 154 and 155. Step 4 is done in plan 156.",
                     "**Step 4, the memory flow (plan 156, `memflow` #349):**",
                     "this session's memory was of version 2 and never upgraded",
                     "names one `download_file_content` call per child copy in the store",
                     "joined turnorigin's stop copy (486 rows)"):
            self.assertIn(part, design)
        ledger = flat("12-ledger.md")
        self.assertIn("The memory (`state/memory.db`) upgrades itself the same way when it is older (plan 156)", ledger)
        self.assertIn("Each child's copy joins the memory beside the ledger at its plan's close (plan 156)", ledger)
        self.assertIn("**the close joins the children's copies**", flat("05b-orchestra-cloud.md"))
        map_ = flat("map.md")
        self.assertIn("now each child's copy is downloaded and joined at its plan's close by itself", map_)
        self.assertIn("11 blocks with 61 actions", map_)  # plan 156 adds no action (the count as plan 188 left it)
        text = read_handover()
        row = text[text.index("| #347-#349 | Plan 156"):].split("\n")[0]
        for part in ("`memflow` (Sonnet, #349, $1.26, not sent back)", "`no such table: main.pl_sessions`",
                     "on main 1215 tests passed", "release 5ea9823 went live", "turnorigin's copy joined (486 rows",
                     "plan-close copy 202"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 4 (each child's copy joined into the memory at close, the memory upgrading itself) is done "
                      "in plan 156", section)

    def test_s1_docs_handover_plan_157_records_step_5_harness_children_on_claude_docs(self):
        """s1.docs.handover (plan 157): the design's Done so far and its corrected 'today', the map and the handover's
        row (#350-#352) record step 5: cards narrowed to .claude/docs/ on a gate card, the question and revision, the
        live commit of 05b by the child; item 7 names step 6 next. 05b is the child's (not on this branch)."""
        design = flat("sessions-design.md")
        for part in ("Step 4 is done in plan 156. Step 5 is done in plan 157.",
                     "found in plan 157: that holds only outside the home's clone",
                     "**Step 5, harness children (plan 157, `harnesskids` #352):**",
                     "a card that changes a `.claude/docs/` file must be a gate card",
                     "the child wrote and committed its own dated entry in `05b-orchestra-cloud.md` from its home's"):
            self.assertIn(part, design)
        map_ = flat("map.md")
        self.assertIn("may change `.claude/docs/` files on a gate card (plan 157)", map_)
        self.assertNotIn("today a child is refused any change of `.claude/`", map_)
        self.assertIn("11 blocks with 61 actions", map_)  # plan 157 adds no action (the count as plan 188 left it)
        text = read_handover()
        row = text[text.index("| #350-#352 | Plan 157"):].split("\n")[0]
        for part in ("`harnesskids` (Sonnet, #352, $1.26, not sent back; it asked once)", "`card.agent_path_faults`",
                     "revision 2, approved in the form, moved it to `test_card.py`", "on main 1222 tests passed",
                     "release 2e8a4b6 went live", "in its question commit e941a95", "plan-close copy 204",
                     "the hook joined memflow's copy (380 rows)"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 5 (harness children on `.claude/docs/` only, every other agent file refused in a card) is "
                      "done in plan 157", section)
        self.assertIn("Next: step 6 (the computer host), when the user attaches a machine", section)

    def test_s1_docs_repos_plan_159_the_design_names_what_is_done_what_is_missing_and_the_choices(self):
        """s1.docs.repos (plan 159): repos-design.md names what is done with its evidence, each missing piece with its
        owner file, the order of work, the risks and the user's four choices; it writes no code."""
        design = flat("repos-design.md")
        for part in ("**Status: a proposal for the user to agree on. Plan 159 writes no code.**",
                     "| `project.json` | **done**", "| The ready check | **done, as a report**",
                     "| Protected branches | **done**", "| Where a plan works | **missing**",
                     "`mcp/actions/plan.py` (`root_of`), `utils/plan/home.py` (`home_clone`)",
                     "the folder whose origin names the same owner and name",
                     "until each skill the table names is loaded in this session's current epoch",
                     "When the clone of part 1 has a `CLAUDE.md` or an `AGENTS.md` at its root",
                     "1 a plan rooted in its repository's clone, 2 the skills table, 3 the repository's own documents, "
                     "4 the stale lines", "## Risks", "## For the user to decide"):
            self.assertIn(part, design)
        self.assertEqual(design.count("(recommended)"), 3)  # choices 2 to 4; choice 1 is the order itself

    def test_s1_docs_handover_plan_159_the_map_points_to_the_design_and_says_what_is_done(self):
        """s1.docs.handover (plan 159): map.md says what is done for this part, points to the design and drops the
        stale Units lines; the handover's row (#353) and item 8 record the plan."""
        map_ = flat("map.md")
        for part in ("done already: `project.json` removed, the plan names its repositories, the ready report",
                     "Its design, a proposal for the user to agree on, is `repos-design.md` (plan 159)",
                     "| Repositories | Named by URL in the plan", "**Repositories by URL**, part"):
            self.assertIn(part, map_)
        for stale in ("Declared in `project.json`", "A Units plan, after Sessions", "With the Units plan"):
            self.assertNotIn(stale, map_)
        text = read_handover()
        row = text[text.index("| #353 | Plan 159"):].split("\n")[0]
        for part in ("the parent's own, no children, no code", "PRs 61 and 62", "`/home/user` is no clone",
                     "plan-close copy 207", "the hook joined harnesskids' copy (429 rows)", "kept no plan"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("8. **Repositories by URL** (`map.md`'s next part): its design is `.claude/docs/repos-design.md` "
                      "(plan 159), a proposal", section)

    def test_s1_docs_handover_plan_160_records_step_1_root_by_url_and_the_users_choices(self):
        """s1.docs.handover (plan 160): the design records the user's four choices, corrects its 'cannot be presented'
        line and marks step 1 done; the map and the handover's row (#354-#356) and item 8 record it."""
        design = flat("repos-design.md")
        for part in ("**Decided (2026-11-29, the user's answers in the form):** the order of work as written",
                     "corrected in plan 160: the shell door works after a `cd` into the clone",
                     "**Step 1, root by URL (plan 160, `rootfind` #356):**",
                     "the current folder's clone first, then the home's clone, then the current folder's direct",
                     "Left: the docstring of `clone_of` still names the old order"):
            self.assertIn(part, design)
        self.assertEqual(design.count("(recommended)"), 3)  # the choices stay as asked; Decided names no recommendation
        map_ = flat("map.md")
        self.assertIn("A plan works in its repository's clone, found by URL from either door", map_)
        self.assertNotIn("a plan for any other repository is refused here", map_)
        text = read_handover()
        row = text[text.index("| #354-#356 | Plan 160"):].split("\n")[0]
        for part in ("`rootfind` (Sonnet, #356, $1.52, sent back once)", "plans 57 to 76 for aegis",
                     "on main 1233 tests passed", "release f7b03c6 went live", "plan-close copy 208"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 1 (a plan rooted in its repository's clone, found by URL) is done in plan 160", section)

    def test_s1_docs_handover_plan_161_records_step_2_the_skills_table(self):
        """s1.docs.handover (plan 161): the design marks step 2 done; the map's MCP and Plan rows name the skills table
        done and part 3 next; the handover's row (#357-#359) and item 8 record it."""
        design = flat("repos-design.md")
        for part in ("**Step 2, the skills table (plan 161, `skilltable` #359):**",
                     "refused until each skill is loaded in the session's current epoch",
                     "the MCP door and the shell door run the same tool", "No other action or tool is refused."):
            self.assertIn(part, design)
        map_ = flat("map.md")
        self.assertIn("The skills table (plan 161): `plan_present` and a child's `take` are refused until the work's "
                      "skills are read", map_)
        self.assertIn("**Repositories by URL**, part", map_)  # part 3 next until plan 162 marked the part done
        self.assertNotIn("parts 2 and 3", map_)
        text = read_handover()
        row = text[text.index("| #357-#359 | Plan 161"):].split("\n")[0]
        for part in ("`skilltable` (Sonnet, #359, $1.89, not sent back)", "on main 1242 tests passed",
                     "release 2e4eb11 went live", "plan-close copy 210", "the hook joined rootfind's copy (498 rows)",
                     "kept in `/home/user/aegis`"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 2 (the skills table) is done in plan 161", section)

    def test_s1_docs_handover_plan_162_records_steps_3_and_4_the_documents_and_the_ready_check(self):
        """s1.docs.handover (plan 162): the design marks steps 3 and 4 done; system.md section 4 says what a repository
        needs now (no harness CI job); the map marks the part done; the handover's row (#360-#362) and item 8 name
        Look-back next."""
        design = flat("repos-design.md")
        for part in ("**Step 3, the repository's own documents (plan 162, `repodocs` #362):**",
                     "one refusal names the unread skills and the unread documents together",
                     "**Step 4, the ready check (plan 162):**", "The four steps are done"):
            self.assertIn(part, design)
        system = flat("system.md")
        for part in ("The line is a report, never a gate (PR 61, plan 160).",
                     "| its own `CLAUDE.md` and `AGENTS.md`, when present, read in this context |",
                     "The repository's CI is its own: the harness adds no CI file and asks for no required check"):
            self.assertIn(part, system)
        for stale in ("a CI job that runs the harness's hard rules", "the plan's first step adds the CI file"):
            self.assertNotIn(stale, system)
        map_ = flat("map.md")
        for part in ("**Repositories by URL**, parts 1 to 4 done (`repos-design.md`, plans 160 to 162)",
                     "the repository's own `CLAUDE.md` and `AGENTS.md` (plan 162)",
                     "2. **Repositories by URL** (was \"Units\"), now done."):
            self.assertIn(part, map_)
        self.assertNotIn("The repository's own documents read before a plan works in it", map_)
        text = read_handover()
        row = text[text.index("| #360-#362 | Plan 162"):].split("\n")[0]
        for part in ("`repodocs` (Sonnet, #362, $1.07, not sent back)", "on main 1249 tests passed",
                     "release ee5e2ec went live", "plan-close copy 213", "the hook joined skilltable's copy (601 rows)",
                     "refused naming `guide(\"work\", \"skills\")`"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Steps 3 (the repository's own documents) and 4 (`system.md` section 4) are done in plan 162: "
                      "the part is done. Next: `map.md`'s next part, Look-back.", section)

    def test_s1_docs_private_plan_164_the_design_of_children_of_other_repositories(self):
        """s1.docs.private (plan 164): private-harness-design.md says what failed in plan 163 and why, compares the
        options and recommends one, names the unknowns and their probe, the order and the user's four choices; the map
        and the handover (rows for plans 163 and 164, item 9) point to it."""
        design = flat("private-harness-design.md")
        for part in ("**Status: a proposal for the user to agree on. Plan 164 writes no code.**",
                     "fatal: could not read Username for 'https://github.com': No such device or address (exit 128)",
                     "A cloud session gets credentials only for its own repositories",
                     "| 2026-11-23, 01:04 to 09:09 | Aegis (plans 71, 75, 76) | 3 | works: AISDLC was still public |",
                     "**Recommended: A.**", "## Unknowns, proven first", "Step 1 proves both with one Haiku session",
                     "**The store folder's case.**", "## The order of work", "## For the user to decide"):
            self.assertIn(part, design)
        self.assertEqual(design.count("(recommended)"), 4)
        map_ = flat("map.md")
        self.assertIn("**Children of other repositories** (`private-harness-design.md`, plan 164), a proposal", map_)
        self.assertIn("First now: **children of other repositories** while AISDLC is private (plan 163 found it)", map_)
        text = read_handover()
        row163 = text[text.index("| aegis #7-#9 | Plan 163"):].split("\n")[0]
        for part in ("`layout.placed` compares names exactly", "the user chose a new `aegis` folder",
                     "(`fatal: could not read Username`, exit 128)", "close still said delivered",
                     "release 68cb814", "plan-close copy 216", "the hook joined repodocs' copy (299 rows)"):
            self.assertIn(part, row163)
        row164 = text[text.index("| #363 | Plan 164"):].split("\n")[0]
        for part in ("the parent's own, no children, no code", "`.claude/docs/private-harness-design.md`, a proposal",
                     "A recommended"):
            self.assertIn(part, row164)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("9. **Children of other repositories** (found in plan 163)", section)
        self.assertIn("`.claude/docs/private-harness-design.md` (plan 164), a proposal", section)  # its choices: plan 165

    def test_s1_docs_decided_plan_165_records_the_choices_and_the_probe_of_add_repo(self):
        """s1.docs.decided (plan 165): the design records the user's four choices and step 1 done with the probe's
        answer (add_repo refused by the auto-mode classifier), sets A aside and lists the ways left; the map's row, the
        handover's row (#364-#366) and item 9 record it."""
        design = flat("private-harness-design.md")
        for part in ("**Decided (2026-11-29, the user's answers in the form):** option A; the probe as its own first step",
                     "**Step 1, the probe (plan 165, `addrepo` #366, Haiku):**",
                     "was refused by Claude Code's auto-mode classifier, not by GitHub and not by a person",
                     "Reason: [Unauthorized Access].", "the parent compared each quote with the child's own transcript",
                     "**So option A as designed does not work** in a child in auto mode.",
                     "| A2 | A: plus an allow rule for `add_repo`", "Next: the user's choice among these"):
            self.assertIn(part, design)
        self.assertIn("agreed on A, whose probe (plan 165) found `add_repo` refused in a child in auto mode: the user "
                      "chooses again", flat("map.md"))
        text = read_handover()
        row = text[text.index("| #364-#366 | Plan 165"):].split("\n")[0]
        for part in ("`addrepo` (Haiku, #366, $0.54, not sent back)", "the saved setup of 2026-11-24 02:45",
                     "refused by Claude Code's auto-mode classifier", "release c574b95", "plan-close copy 221"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 1, the probe, is done in plan 165", section)
        self.assertIn("The user chose A2", section)  # the choice among A2, D and B came after plan 165

    def test_s1_settings_allow_add_repo_plan_166_the_harness_settings_allow_exactly_add_repo(self):
        """s1.settings.allow-add-repo (plan 166): .claude/settings.json allows exactly add_repo beside its four
        unchanged hooks; the design and the handover's row (#367) and item 9 say why and name the probe next."""
        settings = json.loads((HANDOVER.parent.parent / "settings.json").read_text(encoding="utf-8"))
        self.assertNotIn("permissions", settings)  # plan 169 took the allow rule of plan 166 out again
        self.assertEqual(sorted(settings["hooks"]), ["PostToolUse", "PreToolUse", "Stop", "UserPromptSubmit"])
        for event, hooks in settings["hooks"].items():
            self.assertEqual(hooks[0]["hooks"][0]["command"], 'python3 "$CLAUDE_PROJECT_DIR/anchor.py" hook --project',
                             event)
        design = flat("private-harness-design.md")
        for part in ("**The user chose A2 (2026-11-29).**", "**A2 step 1, the allow rule (plan 166):**",
                     "Not proven yet: that an allow rule passes the auto-mode classifier. Plan 167, the probe, shows it"):
            self.assertIn(part, design)
        text = read_handover()
        row = text[text.index("| #367 | Plan 166"):].split("\n")[0]
        for part in ("allows `mcp__claude-code-remote__add_repo`", "a nets test pins the allow list to that one tool",
                     "release 1b32bff", "plan-close copy 223", "the hook joined addrepo's copy (259 rows)"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("its step 1, the allow rule in the harness's `.claude/settings.json`, is done in plan 166", section)
        self.assertIn("its probe, plan 167", section)  # plan 167 ran it and set A2 aside

    def test_s1_docs_probe_two_plan_167_records_the_second_refusal_and_the_ways_left(self):
        """s1.docs.probe-two (plan 167): the design records A2 step 2 done with the platform's own record of the
        refusal, sets A2 aside and lists the ways left (E, B, P); the handover's row (#368-#370) and item 9 say it."""
        design = flat("private-harness-design.md")
        for part in ("**A2 step 2, the probe with the rule (plan 167, `addrepo2` #370, Haiku):**",
                     '"non_execution_kind": "automode-blocked"', '"reason_type": "classifier"',
                     "So an allow rule in the repository's settings does not pass the auto-mode classifier",
                     "**So A2 does not work either.**", "| E | A plan in another repository runs in the parent session",
                     "| P | AISDLC public again"):
            self.assertIn(part, design)
        text = read_handover()
        row = text[text.index("| #368-#370 | Plan 167"):].split("\n")[0]
        for part in ("`addrepo2` (Haiku, #370, $0.48, not sent back)", "refused again by the auto-mode classifier",
                     "`automode-blocked`", "release 65bc700", "plan-close copy 224"):  # $0.48: set right in plan 168
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("so A2 does not work either.", section)  # the user's choice after it: item 10, plan 168

    def test_s1_docs_lanes_plan_168_the_design_of_subagent_lanes(self):
        """s1.docs.lanes (plan 168): subagent-lanes-design.md names why, the lane, what exists with the probe's facts,
        the limits, the design, the unknowns, the order and the user's four choices; the map and the handover (row
        #371, plan 167's cost set right, item 10) point to it."""
        design = flat("subagent-lanes-design.md")
        for part in ("**Status: agreed by the user on 2026-11-30, in building.**",
                     "**subagents inside the parent session**",
                     "| Folder | its own clone of the card's repository, made by the harness under `/home/user/lanes/p<N>-<name>`",
                     "**The probe of 2026-11-29 11:23.**", "**under the parent's session id**",
                     "**each with the agent empty**", "One level: a subagent cannot start subagents of its own.",
                     "**`orchestra.lane {name}`**", "## Unknowns, proven first", "## The order of work",
                     "## The user's choices (2026-11-30)"):  # plan 194: the four choices were made
            self.assertIn(part, design)
        self.assertIn("4. If Claude Code names no subagent: the folder fallback.", design)
        map_ = flat("map.md")
        self.assertIn("**Subagent lanes** (`subagent-lanes-design.md`, plan 168), a proposal", map_)
        self.assertIn("the user chose **subagent lanes** instead", map_)
        text = read_handover()
        row = text[text.index("| #371 | Plan 168"):].split("\n")[0]
        for part in ("the parent's own, no children, no code", "`.claude/docs/subagent-lanes-design.md`, a proposal",
                     "under the parent's session id, the agent empty", "release 5cdbe16", "plan-close copy 226",
                     "the hook joined addrepo2's copy (375 rows)", "its cost at archive was $0.48"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("10. **Subagent lanes** (the user's choice after plan 167)", section)
        self.assertIn("paused by the user after plan 168 and taken up again on 2026-11-30", section)  # plan 194

    def test_s2_settings_no_allow_plan_169_sessions_the_user_guides_attach_only_with_their_allow(self):
        """s2.settings.no-allow (plan 169): the harness settings allow nothing beside their four hooks; the designs,
        the map and the handover (row #372, item 11) say that add_repo asks the user and that lanes are paused."""
        settings = json.loads((HANDOVER.parent.parent / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(settings), ["hooks"])
        self.assertEqual(sorted(settings["hooks"]), ["PostToolUse", "PreToolUse", "Stop", "UserPromptSubmit"])
        self.assertIn("**Then (plan 169).** The user chose to focus on the sessions they guide",
                      flat("private-harness-design.md"))
        self.assertIn("Paused by the user on 2026-11-29 after plan 168, taken up again on 2026-11-30",
                      flat("subagent-lanes-design.md"))
        map_ = flat("map.md")
        self.assertIn("a proposal; paused by the user (plan 169)", map_)
        self.assertIn("attaches another repository only with the user's Allow (`repo.attach`)", map_)
        text = read_handover()
        row = text[text.index("| #372 | Plan 169"):].split("\n")[0]
        for part in ("its gate said allow, no rules", "`gear/translate/repos.py` (`RepoCalls`)",
                     "the rule `repo.attach` asks the user each time", "The allow rule is out of `.claude/settings.json`",
                     "release 3b447e5", "plan-close copy 227"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("11. **Sessions the user guides** (the user's focus after plan 168)", section)
        self.assertIn("Plan 170 proved the whole way in aegis", section)  # the small plan named next in plan 169

    def test_s3_docs_small_plans_170_and_171_the_aegis_proof_and_the_two_small_fixes(self):
        """s3.docs.small (plan 171): the design marks the two small fixes done; the handover's rows record plan 170
        (aegis #10, edit to merge) with plan 169's live prompt, and plan 171; item 11 names what is not proven yet."""
        self.assertIn("**Both done in plan 171:** `layout.placed` matches the name Drive shows to an asked name without "
                      "case", flat("private-harness-design.md"))
        text = read_handover()
        row170 = text[text.index("| aegis #10 | Plan 170"):].split("\n")[0]
        for part in ("`cli verify` ran aegis's own 4 tests green", "`step_done` committed 829b32e",
                     "aegis #10 was merged by `plan.merge` at 9de9b4c", "plan-close copy 229",
                     "release 91b3bad", "plan-close copy 228", "(`decision: ask`, rule `repo.attach`)",
                     "the user saw Claude Code's prompt and allowed it"):
            self.assertIn(part, row170)
        row171 = text[text.index("| #373 | Plan 171"):].split("\n")[0]
        for part in ("`layout.placed` takes a store folder Drive shows in another case for the asked name",
                     "says the plan \"is closed with nothing delivered\" and keeps it as abandoned",
                     "a forgotten child with an own step done still closes delivered"):
            self.assertIn(part, row171)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 171 made the two small fixes.", section)  # its Not proven yet went in plan 176


if __name__ == "__main__":
    unittest.main()
