"""The handover tests of plan 124 onward (plan 135 moved them here word for word from test_handover.py, which was at
the 400-line size limit). Each new plan adds its handover test here; the helpers stay in test_handover.py, their one
owner."""
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


class HandoverPlansTest(unittest.TestCase):
    def test_s1_docs_handover_plan_124_keeps_plan_123s_live_results_and_the_title_fix(self):
        """s1.docs.handover (plan 124): its row (#283) says why an all-time page read 'MR cost 0 to ...' and what it reads
        now; plan 123's notes keep its live results: spend per day equal to the ledger's, the page behind its password,
        the children's platform cost."""
        text = read_handover()
        self.assertIn("| #283 | Plan 124", text)
        row = text[text.index("| #283 | Plan 124"):]
        row = row[:row.index("\n")]
        for part in ("`MR cost up to <end day>`", "`day(0)` is empty", "a range keeps `MR cost <from day> to <to day>`"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 123, the report block"):text.index("## What comes next")].split())
        for part in ("equals the ledger's ($53.44 and $98.40)", "which a browser still asks for", "The three children cost $3.53",
                     "plan 124 names it `MR cost up to 2026-11-26`"):
            self.assertIn(part, notes)

    def test_s1_docs_handover_plan_125_says_a_childs_cost_splits_over_its_working_time(self):
        """s1.docs.handover (plan 125): its row (#284) says a child's cost is spread over the time it worked, cut at
        midnight UTC, and that no child so far crossed it; next item 3 no longer says a child counts on one day only and
        names what is left."""
        text = read_handover()
        self.assertIn("| #284 | Plan 125", text)
        row = text[text.index("| #284 | Plan 125"):]
        row = row[:row.index("\n")]
        for part in ("`costrange.worked`", "cut at midnight UTC by `costrange.shares`", "counts on both days",
                     "counts whole on the day its story began", "0 of the 76 children so far crossed midnight UTC"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertNotIn("counts on one day only", section)
        self.assertIn("spent evenly over its working time (an estimate)", section)

    def test_s1_docs_handover_plan_126_says_the_storys_handback_and_question_rows(self):
        """s1.docs.handover (plan 126): its row (#285) says the doorbell adds a child's handback and question to its story
        at GitHub's time and that they change no state; next item 3 says what is left (a check without the doorbell)."""
        text = read_handover()
        self.assertIn("| #285 | Plan 126", text)
        row = text[text.index("| #285 | Plan 126"):]
        row = row[:row.index("\n")]
        for part in ("its own handback (`handed back`) or question (`asked`)", "at the comment's `created_at` on GitHub",
                     "the wait from its handback to the parent's check is not work", "the rows change no state",
                     "Past children have no such rows"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertNotIn("a handback row in its story would end it there", section)
        self.assertNotIn("`check` reading the handback itself would close it", section)  # done in plan 133

    def test_s1_docs_handover_plan_128_says_why_285_had_no_row_and_how_it_links_now(self):
        """s1.docs.handover (plan 128): its row (#286) says merged MRs keep the plan's number, why #285 had no row, how its
        note links now with no ledger edit, and plan 126's live results."""
        text = read_handover()
        self.assertIn("| #286 | Plan 128", text)
        row = text[text.index("| #286 | Plan 128"):]
        row = row[:row.index("\n")]
        for part in ("kept under the plan's number (`tickets.number`", "`costs.link` takes the plan of a note's desk id first",
                     "#285 of plan 126 was kept as 127", "now links by its desk id", "There is no plan 127",
                     "did not change ($0.53, $22.95)"):
            self.assertIn(part, row)

    def test_s1_docs_handover_plan_129_says_it_is_revised_to_prove_plan_128(self):
        """s1.docs.handover (plan 129): its row (#287) says the plan is revised on purpose to prove plan 128, the two nits it
        fixes and plan 128's live results; next item 3 no longer lists the AC_WORD nit."""
        text = read_handover()
        self.assertIn("| #287 | Plan 129", text)
        row = text[text.index("| #287 | Plan 129"):]
        row = row[:row.index("\n")]
        for part in ("revised once on purpose (rev 2, id 130)", "`AC_WORD =re.compile`", "`SED_RUNS`",
                     "#285 is on plan 126 ($4.77)", "`plan_status` still prints a revision's id"):
            self.assertIn(part, row)
        self.assertNotIn("lacks a space", " ".join(what_comes_next(text).split()))

    def test_s1_docs_handover_plan_131_says_plan_129s_live_proof_and_the_printed_number(self):
        """s1.docs.handover (plan 131): its row (#288) says plan_status and plans_settle print the plan's number and holds
        plan 129's live proof of plan 128."""
        text = read_handover()
        self.assertIn("| #288 | Plan 131", text)
        row = text[text.index("| #288 | Plan 131"):]
        row = row[:row.index("\n")]
        for part in ("`plan_status` prints the plan's number (`tickets.number`)", "`life.open_plans` gives `number`",
                     "stays for `proof`", "`Merge pull request #287 of plan 129`", "its mr.merged note holds 129",
                     "There is no plan 130"):
            self.assertIn(part, row)

    def test_s1_docs_handover_plan_132_says_plans_1_and_15_were_ended_as_dropped(self):
        """s1.docs.handover (plan 132): its row (#289) names the two old plans plans_settle ended as dropped, why, and
        plan 131's live results."""
        text = read_handover()
        self.assertIn("| #289 | Plan 132", text)
        row = text[text.index("| #289 | Plan 132"):]
        row = row[:row.index("\n")]
        for part in ("`plans_settle` with write ended the two old open plans as dropped", "pd-mwkrsla8-ce7ed5 (no 1",
                     "pd-mwmw6a13-0ba9ea (no 15", "closed superseded by a later plan with 0 commits",
                     "gives `no 129, rev 2`"):
            self.assertIn(part, row)

    def test_s1_docs_handover_plan_133_keeps_its_three_children_their_live_results_and_what_is_left(self):
        """s1.docs.handover (plan 133): its row (#294-#296) names the three children and what each built; its notes keep
        what was seen live; next items 2 and 3 say what is seen and what is left."""
        text = read_handover()
        self.assertIn("| #294-#296 | Plan 133", text)
        row = text[text.index("| #294-#296 | Plan 133"):]
        row = row[:row.index("\n")]
        for part in ("`talk.heard` owns keeping a child's comments", "`check` keeps the comments it reads through it",
                     "a card's `gate: true`", "stops with \"touches a gate: read its code, then accept\"",
                     "per session (key: the session id)", "#293, the parent's own"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 133, live**"):text.index("## What comes next")].split())
        for part in ("at its comment's GitHub time (01:40:21, 01:42:06, 01:42:22)", "43,422 bytes in its export and in Drive",
                     "the other two copies were not compared", "shows its sum, $3.34", "was not seen live"):
            self.assertIn(part, notes)
        section = " ".join(what_comes_next(text).split())
        for part in ("3. **The plan after 133**", "Done in plan 133: a card's `gate`"):
            self.assertIn(part, section)
        self.assertNotIn("a card that touches a gate says so", section)

    def test_s1_docs_handover_plan_134_keeps_its_two_children_the_gate_seen_live_and_what_is_left(self):
        """s1.docs.handover (plan 134): its row (#300-#301) names the two gate children and what each built; its notes say
        the shell autopilot stopped at both gates; next items 3, 4 and 6 say what this plan settled."""
        text = read_handover()
        row = text[text.index("| #300-#301 | Plan 134"):].split("\n")[0]
        for part in ("`assemble/engine/git_view.py`", "byte for byte (the parent compared their hashes)", "(376 to 231 lines)",
                     "ledger copies are `.db.xz`", "take `.db.xz` and the older `.db.gz` alike", "#299, the parent's own"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 134, live**"):text.index("## What comes next")].split())
        for part in ("The autopilot does not accept it", "plan 133's gate seen live", "the plan-close copy as `.db.xz`"):
            self.assertIn(part, notes)
        section = " ".join(what_comes_next(text).split())
        for part in ("Seen in plan 134: gate cards stopped by the shell autopilot", "4. **xz copies**: done in plan 134",
                     "`ports.py` has room since plan 134 (231 lines)"):
            self.assertIn(part, section)
        self.assertNotIn("(plan 133 had none)", section)

    def test_s1_docs_handover_plan_135_says_new_plans_add_their_test_here(self):
        """s1.docs.handover (plan 135): its row (#302) says the tests of plan 124 onward are in test_handover_plans.py,
        where each new plan adds its own, and holds plan 134's close results; item 6 says where new tests go."""
        text = read_handover()
        row = text[text.index("| #302 | Plan 135"):].split("\n")[0]
        for part in ("moved word for word from `tests/nets/test_handover.py`", "into `tests/nets/test_handover_plans.py`",
                     "each new plan adds its handover test to `test_handover_plans.py`",
                     "the first `.db.xz`, uploaded whole (259,344 bytes, `application/x-xz`)", "recorded as copy 177"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("since plan 135 each new plan adds its handover test to `tests/nets/test_handover_plans.py`", section)
        self.assertNotIn("split it before the next plan adds its handover test", section)

    def test_s1_docs_handover_plan_136_keeps_its_children_the_two_bugs_and_what_comes_next(self):
        """s1.docs.handover (plan 136): its row (#307-#308) names the two merged gate children and the dropped one; its
        notes keep why each was sent back and the two harness bugs that stopped childpage; next items 3 and 6 say what
        is done, what the user asked for next, and where the locked-test design is."""
        text = read_handover()
        row = text[text.index("| #307-#308 | Plan 136"):].split("\n")[0]
        for part in ("a here-string (`<<<`)", "`TEXT_WRITERS`", "`utils/orchestra/chain.py`", "64 rounds per child",
                     "a child spawned now holds only the anchor and `from`", "`childpage` (Haiku, #309, not merged)",
                     "`.claude/docs/locked-tests-removal.md`"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 136, live**"):text.index("## What comes next")].split())
        for part in ("still ran git unseen", "`cardsync.changed` leaves a `fresh` child out",
                     "`port.ticket(sid)[\"plan\"]` to `issues.upload_words`, not `tickets.numbered`",
                     "The user chose to drop childpage", "a stray `P137-...` folder", "orderchain $1.90",
                     "The order chain itself was not used"):
            self.assertIn(part, notes)
        section = " ".join(what_comes_next(text).split())
        for part in ("done in plan 136: a key per child (the order chain", "fix the two bugs plan 136 found",
                     "build the children page again", "`.claude/docs/locked-tests-removal.md` since plan 136"):
            self.assertIn(part, section)
        self.assertNotIn("a child still holds the order key", section)

    def test_s1_docs_lockdesign_names_every_file_its_replacement_and_the_order_of_removal(self):
        """s1.docs.lockdesign (plan 136): the design of removing the locked-test way is a proposal, names each file of
        the old way with what it becomes, keeps old data readable, and gives the order of removal, step by step."""
        design = (HANDOVER.parent / "locked-tests-removal.md").read_text(encoding="utf-8")
        flat = " ".join(design.split())
        for part in ("**Status: a proposal for the user to agree on. Plan 136 removes nothing.**", "## The files",
                     "## Old data stays readable", "## The order of removal", "## For the user to decide"):
            self.assertIn(part, design)
        for path in ("`utils/orchestra/locked.py`", "`mcp/actions/orchestra.py`", "`utils/orchestra/review.py`",
                     "`utils/plan/grants.py`", "`utils/orchestra/draft.py`", "`tests/utils/test_locked.py`"):
            self.assertIn(path, flat)
        for part in ("1. **Refuse new `acTests`**", "2. **The parent's side**", "3. **The child's side**", "4. **Docs**",
                     "`harness-issue/1`", "**keep**"):
            self.assertIn(part, flat)
        self.assertLessEqual(len(design.splitlines()), 300)

    def test_s1_docs_handover_plan_138_keeps_its_three_fixes_what_was_seen_live_and_what_is_left(self):
        """s1.docs.handover (plan 138): its row (#314-#316) names the three children and what each fixed or built; its
        notes keep plan 136's live results, the order chain and a revised card seen live, the page's figures and what
        is left; next item 3 says the two bugs and the page are done; the orchestrate skill drops its not-fixed note."""
        text = read_handover()
        row = text[text.index("| #314-#316 | Plan 138"):].split("\n")[0]
        for part in ("`cardsync.changed` no longer leaves out a child marked `fresh`", "`tickets.numbered`",
                     "`orderBy: modifiedTime desc`", "`child.ticket.wrong`", "the nets skip `.harness-export` folders",
                     "`run(\"report\", \"children\", {plan})`", "#313, the parent's own"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 138, live**"):text.index("## What comes next")].split())
        for part in ("cardride's stop order (round 1) was the first chain order", "cardride's fix was seen live",
                     "3 children, $3.5481", "84.1 working minutes", "working time is an estimate",
                     "ticketfolder $2.23", "would escape the nets"):
            self.assertIn(part, notes)
        before = " ".join(text[text.index("**Plan 136, live**"):text.index("**Plan 138, live**")].split())
        self.assertIn("the plan-close copy (294,960 bytes) was recorded as copy 181", before)
        section = " ".join(what_comes_next(text).split())
        for part in ("Done in plan 138, the user's word (2026-11-27)", "Seen in plan 138: the order chain's first orders"):
            self.assertIn(part, section)
        skill = (HANDOVER.parents[2] / "harness" / "mcp" / "skill_docs" / "orchestrate" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("plan 138 fixed both", skill)
        self.assertNotIn("not fixed yet", skill)

    def test_s2_docs_handover_plan_140_records_step_1_of_the_locked_test_removal(self):
        """s2.docs.handover (plan 140): its row (#317) says acTests is refused and what stays until steps 2 and 3, and
        holds plan 138's results after its merge; the design marks step 1 done; next item 6 names the steps left."""
        text = read_handover()
        row = text[text.index("| #317 | Plan 140"):].split("\n")[0]
        for part in ("`card.card_problems` refuses a card whose `acTests` is not empty", "an empty list passes",
                     "stay until steps 2 and 3", "marks step 1 done", "recorded as copy 184"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("step 1 (refuse new `acTests`) is done in plan 140, the user's word", section)
        self.assertNotIn("step 1 (refuse new `acTests`) is recommended first", section)
        design = " ".join((HANDOVER.parent / "locked-tests-removal.md").read_text(encoding="utf-8").split())
        for part in ("**Step 1 is done (plan 140", "Done in plan 140: `card.card_problems`"):
            self.assertIn(part, design)

    def test_s2_docs_handover_plan_141_records_steps_2_and_3_so_far_and_the_checks_folder_fix(self):
        """s2.docs.handover (plan 141): its row (#321-#323) says lockshape merged, lockparent's folder card and the
        check's fix, and plan 140's results after its merge; the note names the three limits found; the design says
        steps 2 and 3 run in plan 141; next item 6 says a fix found while children run is the parent's own step."""
        text = read_handover()
        row = text[text.index("| #321-#323 | Plan 141, so far"):].split("\n")[0]
        for part in ("`lockshape` (Haiku, #323, merged)", "the folder `harness/utils/orchestra/`",
                     "`proof.outside` uses `files.matches`", "plan 147's row finishes it", "recorded as copy 185"):
            self.assertIn(part, row)
        note = " ".join(text[text.index("**Plan 141, so far**"):text.index("## What comes next")].split())
        for part in ("A revision cannot add a child once one has started", "`plan.merge` runs only in Deliver",
                     "the check runs from the published release"):
            self.assertIn(part, note)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("lockparent #322, lockshape #323, plan 141", section)
        self.assertIn("A fix found while children run is the parent's own step", section)
        design = " ".join((HANDOVER.parent / "locked-tests-removal.md").read_text(encoding="utf-8").split())
        for part in ("steps 2 and 3 are done in plans 141 and 147 as children", "step 4 is done in plan 149",
                     "the check matches a card's paths with `files.matches`, as the door"):
            self.assertIn(part, design)

    def test_s1_docs_handover_plan_147_finishes_plan_141_and_records_step_3_done(self):
        """s1.docs.handover (plan 147): its row (#325-#329) gives plan 141's end (lockparent merged, lockchild stopped
        for the issue bug), ticketsync's fix and lockchild's removal, and the results on main; the note says both
        children registered; next item 6 says steps 1 to 3 are done; the design marks step 3 done in plan 147."""
        text = read_handover()
        row = text[text.index("| #325-#329 | Plan 147"):].split("\n")[0]
        for part in ("its issue #320 named rev 3 and its newest ticket rev 6", "`ticketsync` (Haiku, #328)",
                     "a running child's issue is never touched", "`lockchild` (Sonnet, #329)",
                     "`locked.py` and `test_locked.py` are deleted", "on main 1157 tests passed"):
            self.assertIn(part, row)
        note = " ".join(text[text.index("**Plan 141, end, and plan 147, live**"):text.index("## What comes next")].split())
        for part in ("both registered with no refusal", "the ticket row and issue #320 name different plans",
                     "ticketsync $0.55 (Haiku), lockchild $1.50 (Sonnet)", "Not seen live yet"):
            self.assertIn(part, note)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("3 (the child's side: lockchild #329, plan 147) are done, and `locked.py` is gone", section)
        self.assertIn("step 4 (docs: `system.md`, `05b-orchestra-cloud.md`, `map.md`) is done in plan 149", section)
        design = " ".join((HANDOVER.parent / "locked-tests-removal.md").read_text(encoding="utf-8").split())
        for part in ("plan 147's `lockchild` (#329", "plan 147's `ticketsync` (#328) fixed tickets first"):
            self.assertIn(part, design)

    def test_s1_docs_wayonly_plan_149_the_docs_describe_no_locked_test_way_as_current(self):
        """s1.docs.wayonly (plan 149): system.md, 05b and map.md describe no lock, no parent's own copy and no locked
        start commit as the way now; the old way is named only as dated history or as old data still read."""
        docs = HANDOVER.parent
        system = " ".join((docs / "system.md").read_text(encoding="utf-8").split())
        cloud = " ".join((docs / "05b-orchestra-cloud.md").read_text(encoding="utf-8").split())
        map_ = " ".join((docs / "map.md").read_text(encoding="utf-8").split())
        for gone in ("The start commit adds a copy; the child's harness refuses any change; the parent runs its own copy",
                     "that adds the locked tests, and opens", "locked tests untouched",
                     "its own copy of the acceptance tests on the PR", "touches the locked tests",
                     "and its acceptance test files"):
            self.assertNotIn(gone, system)
        for part in ("**The tests** are the child's own", "one empty start commit (`#N <name>: start`",
                     "stay in the format and are empty", "The row's plan sha is the one its issue's block names"):
            self.assertIn(part, system)
        self.assertNotIn("The parent's own copy of the locked tests (the ledger) is written over the checkout", cloud)
        self.assertNotIn("The parent runs its own copy at check, so a changed copy cannot pass", cloud)
        self.assertIn("**the locked-test way is removed**", cloud)
        self.assertNotIn("it waits for the user's agreement", map_)
        self.assertIn("The old locked-test way (`acTests`, `lock`, `locked.py`) is removed", map_)

    def test_s1_docs_handover_plan_149_records_step_4_and_the_removal_done(self):
        """s1.docs.handover (plan 149): its row (#330) records step 4 and plan 147's results after its merge; the
        design marks step 4 done; next item 6 says it is done in plan 149."""
        text = read_handover()
        row = text[text.index("| #330 | Plan 149"):].split("\n")[0]
        for part in ("step 4 of the locked-test removal", "describe only the way now", "recorded as copy 192"):
            self.assertIn(part, row)
        design = " ".join((HANDOVER.parent / "locked-tests-removal.md").read_text(encoding="utf-8").split())
        for part in ("step 4 is done in plan 149", "the locked-test way is removed.**", "Done in plan 149: `system.md`"):
            self.assertIn(part, design)

    def test_s4_docs_handover_plan_150_records_the_cleanup_and_the_map_counts_the_code(self):
        """s4.docs.handover (plan 150): its row (#331) records the cleanup and plan 149's results after its merge; item
        1 says a normal plan was merged by plan.merge; item 3 says the export stays out of harness/; the map counts
        9 blocks with 50 actions and 7 skills."""
        text = read_handover()
        row = text[text.index("| #331 | Plan 150"):].split("\\n")[0]
        for part in ("`places.keep_working` keeps a new working folder only when it is not inside the one kept",
                     "a force-added file no longer escapes the nets", "a new issue says its start commit changes no file",
                     "recorded as copy 193"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Seen in plans 140 and 149: a normal plan (no children) merged by `plan.merge`", section)
        self.assertIn("Done in plan 150: an export after a cd into `harness/` stays in the session's outer", section)
        self.assertNotIn("should go to the working folder", section)
        map_ = " ".join((HANDOVER.parent / "map.md").read_text(encoding="utf-8").split())
        self.assertIn("10 blocks with 51 actions", map_)  # plan 152 added the sessions block
        self.assertIn("| 7 skills (`work`, `harness-dev`, `refused`, `store`, `orchestrate`, `report`, `secret`) |", map_)
        self.assertNotIn("7 blocks with 41 actions", map_)

    def test_s1_docs_sessions_plan_151_the_design_names_today_its_parts_order_and_choices(self):
        """s1.docs.sessions (plan 151): the Sessions design is a proposal; it names each capability of map.md section
        1 with what exists today and its file, the six parts, their order as six plans, and the user's five choices."""
        design = " ".join((HANDOVER.parent / "sessions-design.md").read_text(encoding="utf-8").split())
        self.assertIn("**Status: a proposal for the user to agree on. Plan 151 writes no code.**", design)
        for part in ("| Start |", "| List |", "| Message down |", "| Message up |", "| Hand over |", "| Close |",
                     "| Who asked |", "| Memory |", "| Children and `.claude/` |", "| Computer host |"):
            self.assertIn(part, design)
        for where in ("`utils/orchestra/crew.py`", "`utils/forge/sessions.py`", "`utils/orchestra/orders.py`",
                      "`utils/ledger/join.py`", "`gear/rules/git.json`", "`utils/ledger/activity.py`"):
            self.assertIn(where, design)
        for part in ("### 1. One registry of sessions", "### 2. One sessions block, two hosts",
                     "### 3. Who asked: the request rule", "### 4. Children that work on the harness",
                     "### 5. One memory", "### 6. The computer host"):
            self.assertIn(part, design)
        for step in ("1. **Registry**", "2. **Sessions block, cloud host**", "3. **Request rule**",
                     "4. **Memory flow**", "5. **Harness children**", "6. **Computer host**"):
            self.assertIn(step, design)
        choices = design[design.index("## For the user to decide"):]
        for n in range(1, 6):
            self.assertIn(f"{n}. ", choices)

    def test_s1_docs_handover_plan_151_records_the_design_and_the_maps_memory_line(self):
        """s1.docs.handover (plan 151): map.md says the join exists by hand and points to the design; the handover's
        row (#332) and next item 7 name it."""
        map_ = " ".join((HANDOVER.parent / "map.md").read_text(encoding="utf-8").split())
        self.assertIn("`ledger.join` (PR 81) joins downloaded copies into a memory beside it, but only by hand", map_)
        self.assertNotIn("the Drive store holds whole copies that are never joined", map_)
        self.assertIn("`sessions-design.md` (plan 151): six steps, each its own plan", map_)
        text = read_handover()
        row = text[text.index("| #332 | Plan 151"):].split("\\n")[0]
        for part in ("`.claude/docs/sessions-design.md`, a proposal", "five choices for the user", "recorded as copy 194"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("7. **Sessions** (`map.md`'s next part): its design is `.claude/docs/sessions-design.md`", section)

    def test_s1_docs_handover_plan_152_records_the_registry_the_choices_and_the_live_finding(self):
        """s1.docs.handover (plan 152): the design records the user's choices and step 1 done with the live finding;
        12-ledger.md names version 3 and pl_sessions; the map counts the sessions block; the handover's row and item 7."""
        design = " ".join((HANDOVER.parent / "sessions-design.md").read_text(encoding="utf-8").split())
        for part in ("**Agreed by the user on 2026-11-28, as written", "Step 1 is done (plan 152).**",
                     "**Decided (2026-11-28, the user's answers in the form):**", "## Done so far",
                     "`SESSION_STATUS_BUCKET_COMPLETED`"):
            self.assertIn(part, design)
        ledger = " ".join((HANDOVER.parent / "12-ledger.md").read_text(encoding="utf-8").split())
        self.assertIn("Version 3 (plan 152) adds `pl_sessions`, the registry of sessions", ledger)
        self.assertIn("| `pl_sessions` | One session the harness heard of", ledger)
        map_ = " ".join((HANDOVER.parent / "map.md").read_text(encoding="utf-8").split())
        self.assertIn("10 blocks with 51 actions", map_)
        self.assertIn("The registry of sessions (`pl_sessions`, plan 152)", map_)
        text = read_handover()
        row = text[text.index("| #334-#335 | Plan 152"):].split("\\n")[0]
        for part in ("`registry` (Sonnet, #335, $1.57, not sent back)", "schema version 3 adds `pl_sessions`",
                     "Seen live: a real `list_sessions` answer kept five rows", "Found live: the platform's status words"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 1 (the registry) is done in plan 152", section)

    def test_s2_docs_handover_plan_153_records_the_status_words_fix(self):
        """s2.docs.handover (plan 153): the design's Done so far and the handover's row (#336) record that the registry
        reads the platform's status words; next item 7 names step 2."""
        design = " ".join((HANDOVER.parent / "sessions-design.md").read_text(encoding="utf-8").split())
        self.assertIn("**The status words (plan 153):** `state_of` reads `session_status` and `status_bucket`", design)
        text = read_handover()
        row = text[text.index("| #336 | Plan 153"):].split("\\n")[0]
        for part in ("`registry.state_of` reads `session_status` and `status_bucket`", "archived wins, then the bucket",
                     "was red before the change", "recorded as copy 197"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("plan 153 made it read the platform's prefixed status words", section)
        self.assertIn("Next: step 2 (the sessions block, orchestra moved onto it)", section)


if __name__ == "__main__":
    unittest.main()
