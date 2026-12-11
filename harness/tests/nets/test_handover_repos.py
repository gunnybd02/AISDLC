"""The handover tests of plan 172 onward (test_handover_sessions.py is at the 400-line size limit): a child of another
repository with AISDLC public, and what its run found."""
import unittest

from harness.tests.nets.test_handover import HANDOVER, read_handover, what_comes_next


class HandoverReposTest(unittest.TestCase):
    def test_s2_docs_stop_door_plans_172_and_173_the_aegis_child_and_the_stop_export_fix(self):
        """s2.docs.stop-door (plan 173): the handover's rows record plan 172 (a child of aegis from its setup to the
        merge, with AISDLC public, and the refused stop export) and plan 173 (the export by the shell door freed);
        item 11 says AISDLC is public and what plans 172 and 173 did."""
        text = read_handover()
        row172 = text[text.index("| aegis #11-#13 | Plan 172"):].split("\n")[0]
        for part in ("`thanks` (Haiku, aegis #13, $0.30, not sent back)", "(\"Setup script completed\", the harness installed)",
                     "the autopilot merged it at abc5cf3", "its verify ran 0 tests", "control #12 was merged",
                     "the child's handback copy joined the memory (139 rows)", "plan-close copy 232",
                     "refused four times (`child.stopped`)", "release bb830cc", "plan-close copy 230"):
            self.assertIn(part, row172)
        row173 = text[text.index("| #374 | Plan 173"):].split("\n")[0]
        for part in ("freed `ledger.export` only as the MCP tool", "`gear/translate/child.py` (`door_action`)",
                     "anything joined to it, another action or a line not read whole stays `child.stopped`"):
            self.assertIn(part, row173)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("The user made AISDLC public on 2026-11-29: plan 172 ran a child of aegis from its setup to the "
                      "merge, and plan 173 lets a stopped child export its stop copy by the shell door too.", section)

    def test_s1_docs_private_child_plans_174_and_175(self):
        """s1.docs.private-child (plan 176): the rows of plan 174 (the stop copy reached the store by the MCP tool; the
        shell door stays proven by its unit test only) and plan 175 (a child of the private Aegis ran from its setup
        to the merge, AISDLC public); item 11 no longer says a private repository is not proven."""
        text = read_handover()
        row174 = text[text.index("| aegis #14-#16 | Plan 174"):].split("\n")[0]
        for part in ("`welcome` (Haiku, aegis #16, $0.19, not sent back)", "the autopilot merged it at ecaf4bb",
                     "by the MCP tool (`ledger export`, reason stop), not by the shell door, and nothing refused it",
                     "it joined the memory (205 rows)", "the shell door of plan 173 stays proven by its unit test only",
                     "control #15 was merged by `plan.merge` at 35e5f05", "plan-close copy 235",
                     "release 76e1ebf", "plan-close copy 233"):
            self.assertIn(part, row174)
        row175 = text[text.index("| aegis #17-#19 | Plan 175"):].split("\n")[0]
        for part in ("the user made Aegis private for it", "`goodnight` (Haiku, aegis #19, $0.15, not sent back)",
                     "cloned the private repository", "the autopilot merged it at 08f0460",
                     "joined the memory at the close (160 rows)", "its 6 rule checks there are all allow",
                     "control #18 was merged by `plan.merge` at b817b69", "plan-close copy 238",
                     "orchestra works in a private repository other than AISDLC, with AISDLC public"):
            self.assertIn(part, row175)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 175 ran a child of Aegis, made private by the user, from its setup to the merge: with "
                      "AISDLC public, a private repository works too.", section)
        self.assertNotIn("Not proven yet: the same in a private repository other than AISDLC.", section)

    def test_s2_docs_copy_choice_plans_176_to_178(self):
        """s2.docs.copy-choice (plan 178): the rows of plan 176 (the handover rows of 174 and 175), plan 177 (a card
        named the shell door and the child used the MCP tool; the handback copy was kept over the stop copy of its
        minute) and plan 178 (the copy number breaks the tie); item 11 says a card cannot choose the door."""
        text = read_handover()
        row176 = text[text.index("| #375 | Plan 176"):].split("\n")[0]
        for part in ("docs only", "the rows of plans 174 and 175", "its Not proven yet sentence went"):
            self.assertIn(part, row176)
        row177 = text[text.index("| aegis #20-#22 | Plan 177"):].split("\n")[0]
        for part in ("`bedtime` (Haiku, aegis #22, $0.17, not sent back)", "its card's goal named the shell door",
                     "it still exported by the MCP tool", "the autopilot merged it at 92d9cec",
                     "control #21 was merged by `plan.merge` at 596fe58", "plan-close copy 242",
                     "both of minute 1529", "kept the handback copy", "(156 rows)",
                     "release bda988d", "plan-close copy 239"):
            self.assertIn(part, row177)
        row178 = text[text.index("| #376 | Plan 178"):].split("\n")[0]
        for part in ("`synced.seen` keeps a child's newest copy by its minute and then its copy number",
                     "whatever Drive's order", "replaces a kept copy only with a newer one by the same order"):
            self.assertIn(part, row178)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 177 asked a child by its card to export by the shell door; it used the MCP tool all the "
                      "same: a card cannot choose the door, and the shell door stays proven by its unit test only.",
                      section)

    def test_s6_docs_remaining_plan_179(self):
        """s6.docs.remaining (plan 179): the handover row and item 11 say what the fixes do; the orchestrate skill
        names accept's issue close, forget's wait, the stop-copy wait and orchestra.tidy; the store skill ledger.rejoin."""
        from pathlib import Path
        text = read_handover()
        row = text[text.index("| #377 | Plan 179"):].split("\n")[0]
        for part in ("16 copies had 16 clashes", "`mem_plan_ids`", "`ledger.rejoin` keeps the old memory aside",
                     "accept closes the child's issue as completed", "forget closes nothing at once",
                     "`orchestra.tidy` lists the old harness issues and drafts in groups",
                     "waits up to 10 minutes for the child's stop copy", "release 1489578", "plan-close copy 243"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 179 keeps each child's plan rows in the memory (ledger.rejoin repairs the copies joined "
                      "before), closes each child's issue at accept, gives orchestra.tidy for the old issues and drafts, "
                      "and makes the close wait for the stop copy.", section)
        docs = Path(__file__).resolve().parents[2] / "mcp" / "skill_docs"
        orchestrate = " ".join((docs / "orchestrate" / "SKILL.md").read_text(encoding="utf-8").split())
        for part in ("closes the child's issue as completed (plan 179)", "it closes nothing at once",
                     '"its stop copy is not in the store yet"', 'run("orchestra", "tidy", {"repos": ["owner/name"]})'):
            self.assertIn(part, orchestrate)
        store = " ".join((docs / "store" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertIn('ledger_write.rejoin(files=[{"fileId", "title"}])', store)

    def test_s1_docs_live_181(self):
        """s1.docs.live-181 (plan 182): the row of plan 181 says accept closed the child's issue as completed, the close
        waited for the stop copy and the plan row joined with no clash; it ends with plan 179's live results after its
        merge and why there is no plan 180; item 11 says what plan 181 saw live."""
        text = read_handover()
        row = text[text.index("| aegis #23-#25 | Plan 181"):].split("\n")[0]
        for part in ("`cheers` (Haiku, aegis #25, $0.33, not sent back)", "the autopilot merged it at 4fc9e91",
                     "\"Its issue #23 is closed (completed)\"", "closed at 01:22:07 with the reason completed",
                     "\"cheers (its stop copy is not in the store yet)\"", "joined the memory (161 rows, no clash)",
                     "plan 18 in the memory, with its 2 behaviours and 1 verify", "control #24 was merged by `plan.merge` at 55318ee",
                     "plan-close copy 246", "release cfc2bac", "plan-close copy 244",
                     "closed 103 (86 issues as completed, 10 as not planned, 7 drafts)",
                     "plans of 16 of 16 sessions (2 before), 0 clashes",
                     "id 180 is plan 179's second revision"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 181 saw it live: accept closed the child's issue, the close waited for the stop copy, and "
                      "the stop copy's plan row joined the memory with no clash.", section)

    def test_s1_docs_live_183(self):
        """s1.docs.live-183 (plan 184): the rows of plan 182 (the handover row of 181) and plan 183 (the close ended a
        forgotten child's issue, its pull request and an empty plan's control pull request live, from the hook; the
        forgotten child woke when its pull request closed); item 11 says what plan 183 saw."""
        text = read_handover()
        row182 = text[text.index("| #378 | Plan 182"):].split("\n")[0]
        for part in ("docs only", "the row of plan 181", "there is no plan 180"):
            self.assertIn(part, row182)
        row183 = text[text.index("| aegis #26-#28 | Plan 183"):].split("\n")[0]
        for part in ("`wave` (Haiku, aegis #28, $0.11, never merged)", "its card had `gate: true`",
                     "\"wave touches a gate", "after forget, issue #26 and pull request #28 were still open",
                     "closed at 01:45:57 with the reason not planned", "#28 closed, not merged",
                     "control #27 closed, not merged", "kept as abandoned", "from the hook",
                     "it joined the memory (150 rows, no clash)", "plan-close copy 249",
                     "forget sends no stop order", "woke when its pull request was closed",
                     "release 608351d", "plan-close copy 247"):
            self.assertIn(part, row183)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 183 saw the close end a forgotten child's issue (not planned) and its pull request, and the "
                      "control pull request of a plan closed with nothing delivered.", section)

    def test_s2_docs_forget_stop_185(self):
        """s2.docs.forget-stop (plan 185): the rows of plan 184 (the handover rows of 182 and 183) and plan 185 (forget
        posts the child's stop order with accept's code); item 11 and the orchestrate skill say so."""
        from pathlib import Path
        text = read_handover()
        row184 = text[text.index("| #379 | Plan 184"):].split("\n")[0]
        for part in ("docs only", "the rows of plans 182 and 183", "plan-close copy 250"):
            self.assertIn(part, row184)
        row185 = text[text.index("| #380 | Plan 185"):].split("\n")[0]
        for part in ("forget tells the child to stop", "with accept's code (`orders.give`)",
                     "posted as a review on the child's draft and counted as sent", "the `send_message` call",
                     "`orchestra.forget` passes its GitHub port", "the close waits for that copy, as after accept",
                     "forget still closes nothing", "Not proven live yet"):
            self.assertIn(part, row185)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 185 makes forget post the child's stop order, as accept does: the forgotten child uploads "
                      "its stop copy and ends (not proven live yet).", section)
        skill = Path(__file__).resolve().parents[2] / "mcp" / "skill_docs" / "orchestrate" / "SKILL.md"
        orchestrate = " ".join(skill.read_text(encoding="utf-8").split())
        for part in ("it closes nothing at once", "It posts the child's signed stop order as a review on its draft, as "
                     "accept does (plan 185", "the child uploads its stop copy and ends, and the close waits for that copy"):
            self.assertIn(part, orchestrate)

    def test_s1_docs_lookback_design_187(self):
        """s1.docs.lookback-design (plan 187): the Look-back design names the four questions, what exists, five steps,
        the risks and five choices; map.md and the handover point at it; handover item 7 no longer names Repositories
        by URL as next; the rows of plans 186 and 187 are there."""
        from pathlib import Path
        docs = Path(__file__).resolve().parents[3] / ".claude" / "docs"
        design = " ".join((docs / "lookback-design.md").read_text(encoding="utf-8").split())
        for part in ("**Status: a proposal for the user to agree on. Plan 187 writes no code.**",
                     "1. Why is this code here?", "2. What did plan N do?", "3. What did we learn?",
                     "4. What did it cost?", "## What exists today", "`pl_annotations` has 0 rows",
                     "`lookback.plan {plan}`", "`lookback.trace {sha}` or `{path, line}`", "`lookback.notes {plan}`",
                     "`lookback.cost {plan}`", "## The order of work", "## Risks", "## For the user to decide",
                     "5. The answers: text in the chat (recommended)"):
            self.assertIn(part, design)
        mapped = " ".join((docs / "map.md").read_text(encoding="utf-8").split())
        self.assertIn("**Look-back** (`lookback-design.md`, plan 187), a proposal", mapped)
        self.assertNotIn("A Look-back plan, after Repositories by URL", mapped)
        text = read_handover()
        row186 = text[text.index("| aegis #29-#31 | Plan 186"):].split("\n")[0]
        for part in ("`salute` (Haiku, aegis #31, $0.16, never merged)",
                     "\"The signed order to salute (stop, round 1) is posted as a review on its draft\"",
                     "\"salute (its stop copy is not in the store yet)\"", "the child took the order at 02:40:11",
                     "its stop copy reached the store at 02:40:19", "closed issue #29 (not planned)",
                     "the stop copy joined the memory (183 rows)", "plan-close copy 253", "release 3610e70"):
            self.assertIn(part, row186)
        row187 = text[text.index("| #381 | Plan 187"):].split("\n")[0]
        for part in ("docs only", "`.claude/docs/lookback-design.md`", "five steps", "five choices for the user"):
            self.assertIn(part, row187)
        section = " ".join(what_comes_next(text).split())
        self.assertNotIn("until then `map.md`'s next part, Repositories by URL", section)
        self.assertIn("Plan 186 saw it live: the forgotten child took the stop order, uploaded its stop copy and ended",
                      section)
        self.assertIn("12. **Look-back** (`map.md`'s next part): its design is `.claude/docs/lookback-design.md` "
                      "(plan 187)", section)

    def test_s6_docs_lookback_188(self):
        """s6.docs.lookback (plan 188): the skill lookback says when to use each action, the design records the six
        choices and the build, map.md, 12-ledger.md and the handover say what Look-back does."""
        from pathlib import Path
        docs = Path(__file__).resolve().parents[3] / ".claude" / "docs"
        skill = " ".join((Path(__file__).resolve().parents[2] / "mcp" / "skill_docs" / "lookback" / "SKILL.md")
                         .read_text(encoding="utf-8").split())
        for part in ("name: lookback", 'run("lookback", "plan", {"plan": 185})', 'run("lookback", "trace", {"sha": "f46f4c9"})',
                     'run("lookback", "notes", {"plan": 186})', 'run("lookback", "cost", {"plan": 186})',
                     "A plan's desk id", "the hook joins it into the memory", "Every close answer", "`Review:` line",
                     "the cost page's numbers"):
            self.assertIn(part, skill)
        design = " ".join((docs / "lookback-design.md").read_text(encoding="utf-8").split())
        for part in ("**Decided (2026-11-30, the user's answers in the form):**", "A sixth choice",
                     "**Built (plan 188):**", "`utils/ledger/storeplans.py`", "`utils/ledger/plancost.py`"):
            self.assertIn(part, design)
        mapped = " ".join((docs / "map.md").read_text(encoding="utf-8").split())
        for part in ("Look-back (plan 188): the read-only block `lookback`", "11 blocks with 61 actions",
                     "8 skills", "built in one plan, plan 188"):
            self.assertIn(part, mapped)
        ledger = " ".join((docs / "12-ledger.md").read_text(encoding="utf-8").split())
        for part in ("through the block `lookback` (plan 188)", "`store.plan_folder` and `store.copy`",
                     "Every close answer asks for one review"):
            self.assertIn(part, ledger)
        text = read_handover()
        row = text[text.index("| #382 | Plan 188"):].split("\n")[0]
        for part in ("all five steps of plan 187's design in one plan", "`utils/ledger/storeplans.py`",
                     "`lookback.plan`", "`lookback.trace`", "`lookback.notes`", "`lookback.cost`", "a `Review:` line",
                     "The live checks run after the merge"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 188 built all five steps in one plan, as the user asked (skill `lookback`).", section)

    def test_s3_docs_lookback_live_189(self):
        """s3.docs.lookback-live (plan 189): the row of plan 189 records plan 188's live checks and the three fixes;
        item 12 says they passed and what is not proven live."""
        text = read_handover()
        row = text[text.index("| #383 | Plan 189"):].split("\n")[0]
        for part in ("release 33ec71e", "plan-close copy 255", "its merge answer had no `Review:` line",
                     'id 180 as "revision 2 of plan 179"', "its copy named, downloaded and joined by the hook (332 rows)",
                     "Aegis's 0f508fb to plan 181", "the first commit f739740 to no link",
                     "matched the cost page ($2.780494 and $0.161686)", "the review of plan 188 was written and read back",
                     "asked for 100 folders, an answer too big for the hook", "now 20, newest first, no content snippets",
                     "a story listed a behaviour once per revision (now once)", 'read "Now: executing"'):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Its live checks after the merge passed on real plans, commits, copies and costs (row #383), and "
                      "plan 189 fixed the three things they found. Not proven live: a fresh ledger carrying the plan "
                      "number on (its unit test only).", section)

    def test_s5_docs_four_fixes_191(self):
        """s5.docs.four-fixes (plan 191): the row of plan 190 records its run and the four things it found; the row of
        plan 191 names each fix; item 12 points at them."""
        text = read_handover()
        found = text[text.index("| aegis #32-#36, #384-#385 | Plan 190"):].split("\n")[0]
        for part in ("the first plan with children in two repositories", "plan-close copy 260", "$4.19 in all",
                     "traced all nine function files to their plans by their issue titles",
                     "lookback asked the same search 12 times", "ended the watch its handback review needed",
                     "nod's failed with database is locked", "named `.db.gz` copies"):
            self.assertIn(part, found)
        fixed = text[text.index("| #386 | Plan 191"):].split("\n")[0]
        for part in ("asks newest first, 20 at most", "`BEGIN IMMEDIATE`", "4 of 6 failed with database is locked",
                     "keeps a copy expected when its join raised", "`merge-children-running`", "names `.db.xz`"):
            self.assertIn(part, fixed)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 190 ran children in Aegis and AISDLC and a fresh session, and found four bugs; plan 191 fixed "
                      "them (row #386).", section)

    def test_s5_docs_branch_turn_192(self):
        """s5.docs.branch-turn (plan 192): the fresh session's row records its plan 191 and found 5, 6 and 7; the row of
        plan 192 names each fix; item 12 points at them."""
        text = read_handover()
        fresh = text[text.index("| fresh session | Plan 191 of the fresh Haiku session"):].split("\n")[0]
        for part in ("the first live proof that a fresh ledger's numbers carry on from the store",
                     "the store holds two P191 folders", "refused with no next step named (found 5)",
                     "`ledger.join` (274 rows)", "made before the close (found 7)"):
            self.assertIn(part, fresh)
        fixed = text[text.index("| #387 | Plan 192"):].split("\n")[0]
        for part in ("`plan/p<N>-<6 hex of its desk id>`", "name `git switch -c` that branch", "`store.folder_searched`",
                     "not this ledger's own (`store.folder` notes)", "`cli_live.turn_update`",
                     "at most once in 10 minutes"):
            self.assertIn(part, fixed)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("The fresh session's plan proved live that a fresh ledger's number carries on from the store; plan "
                      "192 made the harness make a plan's branch", section)

    def test_s3_docs_lanes_who_194(self):
        """s3.docs.lanes-who (plan 194): the lanes design holds the user's choices of 2026-11-30; the handover's rows
        record plan 193 and plan 194; item 10 points at step 2."""
        design = " ".join((HANDOVER.parent / "subagent-lanes-design.md").read_text(encoding="utf-8").split())
        for part in ("**Status: agreed by the user on 2026-11-30, in building.**", "| `orchestra session` |",
                     "| `orchestra own` |", "carries `agent_id` and `agent_type`", "4. If Claude Code names no "
                     "subagent: the folder fallback.", "3. Lanes at once: set per plan by the user"):
            self.assertIn(part, design)
        self.assertNotIn("## For the user to decide", design)
        map_ = " ".join((HANDOVER.parent / "map.md").read_text(encoding="utf-8").split())
        self.assertIn("Since plan 194 the ledger's `agent` names a subagent's calls", map_)
        self.assertIn("it is built as a second mode beside the child sessions, `orchestra own`", map_)
        text = read_handover()
        row193 = text[text.index("| aegis #37-#42 | Plan 193"):].split("\n")[0]
        for part in ("The form's one Approve covered both children's cards", "`planof` (aegis #41, $0.20)",
                     "`kidsof` (aegis #42, $0.30)", "refused while they ran (`merge-children-running`, live)",
                     "its ledger is lost", "Not proven live: joins at once"):
            self.assertIn(part, row193)
        row194 = text[text.index("| #388 | Plan 194"):].split("\n")[0]
        for part in ("`Event.agent` is read from the hook input's `agent_id`",
                     "`act_tool_calls`, `act_rule_decisions` and `act_skill_loads`", "(`orchestra session`, "
                     "`orchestra own`)"):
            self.assertIn(part, row194)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Step 1, who made each call, is plan 194 (row #388);", section)  # plan 195 built the rest

    def test_s8_docs_lanes_195(self):
        """s8.docs.lanes (plan 195): the lanes skill says how mode own runs; the design says what plan 195 built and
        what only the live run proves; the map and the handover (row #389, item 10) point at it."""
        skill = " ".join((HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs" / "lanes" / "SKILL.md")
                         .read_text(encoding="utf-8").split())
        for part in ('"orchestra": {"mode": "own", "atOnce": 2}', 'run("orchestra", "lane", {"name": "<card>"})',
                     '{"block": "orchestra", "action": "take", "args": {"lane": "<name>"}}',
                     'run("plan", "test_add", {"file", "behavior", "what"})', "the answer gives the `SendMessage` call",
                     "It waits for no lane copy", "under `subagents/`"):
            self.assertIn(part, skill)
        design = " ".join((HANDOVER.parent / "subagent-lanes-design.md").read_text(encoding="utf-8").split())
        for part in ("**Built in plan 195**", "key `<parent>~<name>`", "The folder fallback was not needed",
                     "Not proven until the live run: Claude Code's auto-mode classifier"):
            self.assertIn(part, design)
        map_ = " ".join((HANDOVER.parent / "map.md").read_text(encoding="utf-8").split())
        self.assertIn("built in plans 194 and 195 (skill `lanes`); proven live in plans 196 to 207", map_)  # plan 211
        text = read_handover()
        row = text[text.index("| #389 | Plan 195"):].split("\n")[0]
        for part in ("steps 2 to 5 in one plan of 8 steps", "`lanes.routed`", "`plan.test_add`", "`lane.cli`",
                     "`orchestra.lane`", "`lanecost.py`", "A drill runs two lanes from take to close",
                     "Not proven until the live run"):
            self.assertIn(part, row)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("the rest is plan 195 (row #389), proven by unit tests and a drill of two lanes.", section)

    def test_s6_docs_lane_fixes_196_and_199(self):
        """s6.docs.lane-fixes (plan 199): the rows of plan 196 (two lanes at once live, five problems found) and plan
        199 (the five fixed); item 10 says so and what comes next; the skills name plan.undo."""
        text = read_handover()
        row196 = text[text.index("| aegis #43-#44, #390 | Plan 196"):].split("\n")[0]
        for part in ("`hug` in Aegis (aegis #43, merged at 778cf5c)", "`lifetest` in AISDLC (#390, merged at e17f05e)",
                     "`~hug` 20 calls and `~lifetest` 14", "75 and 52 token rows", "copies 267 and 268",
                     "Found five problems, fixed in plan 199", "cut at 2000 characters, losing the Usage line"):
            self.assertIn(part, row196)
        row199 = text[text.index("| #391 | Plan 199"):].split("\n")[0]
        for part in ("`talk.kept_text`", "`lanecost.use`", "`files.is_test` leaves out `.pyc`", "The action `plan.undo`",
                     "one refused path deletes nothing", "sends no message", "not proven live yet: a lane using `plan.undo`"):
            self.assertIn(part, row199)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("Plan 196 ran two lanes at once live (Aegis and AISDLC, row aegis #43-#44, #390) and found five "
                      "problems; plan 199 fixed them (row #391).", section)
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        for name in ("lanes", "refused", "work"):
            with self.subTest(skill=name):
                undo = 'run("plan", "undo", {"files": [...]})' if name == "lanes" else "plan_write.undo(files=[...])"
                self.assertIn(undo, (skills / name / "SKILL.md").read_text(encoding="utf-8"))

    def test_s2_docs_adopt_question_200_and_203(self):
        """s2.docs.adopt-question (plan 203): the rows of plan 200 (the fixes of plan 199 seen live, the skipped step
        found) and plan 203 (step_done adopts a question commit); item 10 says so; the skills name the adoption."""
        text = read_handover()
        row200 = text[text.index("| aegis #45-#46, #392 | Plan 200"):].split("\n")[0]
        for part in ("`wave` in Aegis (aegis #45, merged at e153fcf)", "`lanecost` in AISDLC (#392, merged at aae4a46)",
                     "All five fixes seen live", "`plan.undo` deleted three stray files", "copies 270 and 271",
                     "the check found 0 of 2 until a send-back", "fixed in plan 203"):
            self.assertIn(part, row200)
        row203 = text[text.index("| #393 | Plan 203"):].split("\n")[0]
        for part in ("`steps.asked_commits`", "hold only files the plan allows", "`steps.adopt`",
                     "never adopted again", "not proven live yet"):
            self.assertIn(part, row203)
        section = " ".join(what_comes_next(text).split())
        self.assertIn("plan 203 lets `step_done` adopt that commit (row #393)", section)
        skills = HANDOVER.parent.parent.parent / "harness" / "mcp" / "skill_docs"
        for name in ("orchestrate", "lanes", "work"):
            with self.subTest(skill=name):
                words = " ".join((skills / name / "SKILL.md").read_text(encoding="utf-8").split())
                self.assertRegex(words, r"`?step_done`? adopts (that|the question's|that question) commit")


if __name__ == "__main__":
    unittest.main()
