"""p103.handover: the handover says what really happened in plan 102, and what comes next follows from it.

The handover is read as text: the test checks the facts and the next items it must carry, and that the wrong notes
are gone.
"""
import unittest

from harness.tests import CODE_DIR

HANDOVER = CODE_DIR / ".claude" / "docs" / "handover.md"


def read_handover():
    return HANDOVER.read_text(encoding="utf-8")


def plan_102(text):
    """The notes of plan 102: from its header to the next section."""
    start = text.index("**Plan 102, live**")
    return text[start:text.index("## What comes next")]


def what_comes_next(text):
    """The section of the next items: from its header to the end."""
    return text[text.index("## What comes next"):]


def item_1(text):
    """The first next item: from its number to the second item."""
    section = what_comes_next(text)
    return section[section.index("1. **Publish main"):section.index("2. **Autopilot")]


class HandoverTest(unittest.TestCase):
    def test_ac1_plan_102_names_the_release_before_196_and_says_no_race(self):
        """AC1: plan 102 says the shell doors ran release 90139c06ec0d (before #196): the doorbell's 'no CI' was the old bug, no race."""
        notes = plan_102(read_handover())
        self.assertIn("release 90139c06ec0d", notes)
        self.assertIn("built before #196", notes)
        self.assertIn("old bug, not a race", notes)
        self.assertIn("old doorbell", notes)

    def test_ac2_cli_live_update_on_main_fast_forwards_with_no_form_and_the_form_note_is_gone(self):
        """AC2: it says cli live update (on main) fast-forwards main and puts it in force with no form, the 'needs a form' note is gone."""
        text = read_handover()
        notes = plan_102(text)
        self.assertIn("`cli live update` (on main)", notes)
        self.assertIn("fast-forwards `main`", notes)
        self.assertIn("No form", notes)
        self.assertNotIn("needs a form", text)
        self.assertNotIn("fast-forwarded only with the user's form", text)

    def test_ac3_it_records_the_first_live_plan_merge_of_199(self):
        """AC3: it records the first live plan.merge: #199 merged at 6d7f1ffe7a53, CI green, no form, orchestra close then delivered."""
        notes = plan_102(read_handover())
        self.assertIn("first live `plan.merge`", notes)
        self.assertIn("#199", notes)
        self.assertIn("6d7f1ffe7a53", notes)
        self.assertIn("CI green", notes)
        self.assertIn("no form", notes)
        self.assertIn("`orchestra close`", notes)
        self.assertIn("delivered", notes)
        self.assertNotIn("in the next handover", notes)

    def test_ac4_next_item_1_publishes_main_and_checks_waiting_sessions_and_a_normal_plan(self):
        """AC4: next item 1: publish main by cli live update right after children merge, check waiting, sessions/ and a normal plan live."""
        item = item_1(read_handover())
        self.assertIn("Publish main", item)
        self.assertIn("`cli live update`", item)
        self.assertIn("children are merged", item)
        self.assertIn("waits", item)
        self.assertIn("`sessions/`", item)
        self.assertIn("normal plan", item)

    def test_ac5_next_item_1_re_adds_the_e2e_refusal_check_and_the_base_branch_race_item_is_gone(self):
        """AC5: next item 1 also lists re-adding the e2e check that a merged plan refuses a new edit, the base-branch race item is gone."""
        text = read_handover()
        item = item_1(text)
        self.assertIn("tests/e2e/test_flow.py", item)
        self.assertIn("refuses a new edit", item)
        section = what_comes_next(text)
        self.assertNotIn("base-branch", section)
        self.assertNotIn("ci_state", section)

    def test_plan_106_notes_say_ci_moved_into_the_session_and_github_never_sees_the_loaded_key(self):
        """s2.docs.handover (plan 106): its notes keep the key test (a fake token answers the same, so GitHub never
        sees the loaded key) and the removed workflow; CI on GitHub is no longer a next item."""
        text = read_handover()
        notes = text[text.index("**Plan 106, live"):text.index("**Plan 107, live")]
        for part in ("`CLAUDE_ENV_FILE`", "a fake token or none", "GitHub never sees the loaded key",
                     "No GitHub workflow any more", "`plan.merge` merges with no CI for every plan", "$2.26 in all"):
            self.assertIn(part, notes)
        self.assertNotIn("about $1.75", notes)
        self.assertNotIn("CI in the session, not on GitHub", what_comes_next(text))

    def test_plan_107_notes_say_part_3a_works_and_the_stop_order_comes_too_late(self):
        """s1.docs.handover (plan 107): take held the child until it watched, each handback's review on the control
        pull request woke the parent with no send_message, and the stop order posted after the merge never reached the
        child; the next item 2 is that stop order and the no-CI check-in, and part 3a is no longer to see live."""
        text = read_handover()
        notes = text[text.index("**Plan 107, live"):text.index("## What comes next")]
        for part in ("Take held each child until it watched its draft", "each review woke the parent at once",
                     "no `send_message`", "the stop order never reaches the child", "GitHub ends the child's watch"):
            self.assertIn(part, notes)
        section = what_comes_next(text)
        self.assertNotIn("part 3a, see it live", section)
        self.assertNotIn("re-add the one-flow e2e check", section)

    def test_plan_108_keeps_the_stop_order_before_the_merge_and_the_next_live_check(self):
        """s1.docs.handover (plan 108): its row says accept posts the stop order before the merge and the doorbell
        gives no check-in with no CI; its notes say its own children still got the stop after the merge (the old
        release); next item 2 is to see the stop order arrive."""
        text = read_handover()
        self.assertIn("| #222-#224 | Plan 108", text)
        self.assertIn("before the merge, while the child still watches", text)
        notes = text[text.index("**Plan 108, live"):text.index("**Plan 109, live")]
        self.assertIn("still posted each stop order after the merge", notes)
        self.assertNotIn("No CI wakes you here", what_comes_next(text))

    def test_plan_109_says_the_stop_order_arrived_and_part_3a_works_end_to_end(self):
        """s1.docs.handover (plan 109): its row names the merge that waits for GitHub and the bare step_done on the
        control branch; its notes say the stop order arrived and the child uploaded its stop copy; next item 2 is
        what is left, no longer to see the stop order arrive."""
        text = read_handover()
        self.assertIn("| #227-#229 | Plan 109", text)
        for part in ("`HEAD_WAITS`", "`draft.control_start`", "a bare `step_done` commits there"):
            self.assertIn(part, text)
        notes = text[text.index("**Plan 109, live"):text.index("**Plan 110")]
        for part in ("the stop order arrives", "child-stop-2026-11-25-0525-2.db.gz", "Part 3a now works end to end"):
            self.assertIn(part, notes)
        section = what_comes_next(text)
        self.assertIn("2. **Autopilot: what is left**", section)
        self.assertNotIn("see the stop order arrive", section)

    def test_plan_110_says_why_child_uploads_were_refused_and_what_changed(self):
        """s1.docs.handover (plan 110): the refused call held the ledger as base64 because fill swapped the file
        reference for the bytes; the row names the three children; next item 2 is to see uploads by reference land
        whole, no longer to find why uploads are refused."""
        text = read_handover()
        self.assertIn("| #232-#235 | Plan 110", text)
        notes = " ".join(text[text.index("**Plan 110"):text.index("## What comes next")].split())
        for part in ("data exfiltration", "held the whole gzipped ledger as base64 text", "`fill.complete` swapped",
                     "refkeep (#233)", "sizecheck (#234)", "sizefix (#235", "This is no way around the classifier"):
            self.assertIn(part, notes)
        section = what_comes_next(text)
        self.assertIn("uploads by file reference (plan 110) land whole", section)
        self.assertNotIn("find which upload calls it refuses", section)

    def test_plan_113_says_a_revised_card_cannot_reach_a_started_child_and_what_comes_next(self):
        """s1.docs.handover (plan 113): its row names childusage (#240); its notes name the three gaps (the card plan,
        the fixed issue and ticket, the work never committed) and what was also seen; next item 3 is the plan after
        113, with costreport and mrrecord on their right cards, cardsync and wipsave."""
        text = read_handover()
        self.assertIn("| #240 | Plan 113", text)
        notes = " ".join(text[text.index("**Plan 113, live"):text.index("## What comes next")].split())
        for part in ("a revised card cannot reach a started child", "take answers \"open already\"",
                     "`tickets` opens no issue once a child has started", "A stuck child's work is never committed",
                     "rightly ignores a plain message", "MCP door's 60 s", "`project/sessions`", "second `AISDLC`"):
            self.assertIn(part, notes)
        self.assertNotIn("The plan after 113", what_comes_next(text))  # done in plan 116
    def test_plan_116_says_how_the_debt_was_paid_and_what_comes_next(self):
        """s1.docs.handover (plan 116): its row names the four children (#248-#251); its notes say which code the
        parent read, why costreport was sent back and restarted, and that its page no longer loads the gate; the plan
        after 116 is done in plan 119."""
        text = read_handover()
        self.assertIn("| #248-#251 | Plan 116", text)
        notes = " ".join(text[text.index("**Plan 116, live"):text.index("## What comes next")].split())
        for part in ("the debt of plan 113", "wrote its own `assets/gate.js`", "keyed a child by name only",
                     "failed its mac", "round count then ran ahead", "no longer loads `assets/gate.js`"):
            self.assertIn(part, notes)
        self.assertNotIn("The plan after 116", what_comes_next(text))  # done in plan 119

    def test_plan_119_says_how_the_debt_was_paid_and_what_is_left(self):
        """s1.docs.handover (plan 119): its row names the four children (#257-#260) and the gate tag; its notes say
        why doorguard was sent back twice, that the orders arrived, that a control branch cannot document what its
        children add, and what runs live after the merge; the plan after 119 is done in plan 120."""
        text = read_handover()
        self.assertIn("| #257-#260 | Plan 119", text)
        row = text[text.index("| #257-#260 | Plan 119"):]
        row = row[:row.index("\n")]
        for part in ("loads `assets/gate.js` in its head again", "`| words <base64url>`", "any round above the last",
                     "the harness project's `sessions/`", "`store.working`", "sent back twice"):
            self.assertIn(part, row.replace("\\|", "|"))
        notes = " ".join(text[text.index("**Plan 119, live"):text.index("## What comes next")].split())
        for part in ("awk, flock, setsid, script, su, tmux or ssh", "`rg --pre`", "reached the child as signed reviews",
                     "a control branch cannot document what its children add", "second `AISDLC` folder is still not",
                     "the user's Allow", "republished behind its password"):
            self.assertIn(part, notes)
        self.assertNotIn("The plan after 119", what_comes_next(text))  # done in plan 120

    def test_plan_120_says_why_three_children_were_sent_back_and_what_is_left(self):
        """s1.docs.handover (plan 120): its row names the four children (#266-#269) and what each does; its notes say
        why cardscope, childcost and pricecard were sent back, the published prices, the gap of plan 119's children and
        what runs live after the merge; next item 3 is the plan after 120, the gate a card names first."""
        text = read_handover()
        self.assertIn("| #266-#269 | Plan 120", text)
        row = text[text.index("| #266-#269 | Plan 120"):]
        row = row[:row.index("\n")]
        for part in ("`outside its card: <path>`", "fails closed", "`archive_session`", "`cost_usd`",
                     "`cache_write_1h` priced 2 times", "`claude-haiku-5-5:long`", "`autopilot.SHELL_CALL`"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 120, live"):text.index("## What comes next")].split())
        for part in ("a gate fails closed", "`cache_read_tokens`, `cache_write_tokens` and `last_served_model`",
                     "the ledger only grows", "filled `pl_prices` only when it was empty",
                     "showed $3.34 where the platform's records of their sessions say $6.44",
                     "whose JSON held the word `git`", "ring through MCP and read its code first",
                     "republished behind its password"):
            self.assertIn(part, notes)
        section = " ".join(what_comes_next(text).split())
        for part in ("a key per child", "a heredoc holding the word `git`"):  # still next; the rest done in plan 133
            self.assertIn(part, section)

    def test_plan_121_says_how_plan_120_missed_live_and_what_was_fixed(self):
        """s1.docs.handover (plan 121): its row names the two children (#273-#274) and what each fixes; its notes say
        why no child record was kept, how cache writes were counted twice, that the page was not published, and what
        runs live after the merge."""
        text = read_handover()
        self.assertIn("| #273-#274 | Plan 121", text)
        row = text[text.index("| #273-#274 | Plan 121"):]
        row = row[:row.index("\n")]
        for part in ("`doorbell.words`, its one owner", "MCP text blocks", "its final counts",
                     "a `cache_write` row left beside an equal `cache_write_1h` is gone"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 121, live"):text.index("## What comes next")].split())
        for part in ("kept no cost record", "parsed only a plain string", "its tests fed plain strings",
                     "3,895 messages held both with the same tokens", "16.0M cache-write tokens counted twice",
                     "did not publish the page", "`usage_backfill` with write true (the repair)",
                     "republished behind its password"):
            self.assertIn(part, notes)

    def test_plans_121_and_122_say_what_the_repair_and_the_records_showed_live(self):
        """s1.docs.handover (plan 122): its row says the cache-write column now holds 1-hour writes; the live notes say
        the repair left no double, the 15 child records, the page's total and why its tool calls read 0; next item 3
        names keeping a handback comment at check and a restarted child's two sessions."""
        text = read_handover()
        self.assertIn("| #275 | Plan 122", text)
        row = text[text.index("| #275 | Plan 122"):]
        self.assertIn("adds `cache_write_1h` to `cache_write` in a row's counts", row[:row.index("\n")])
        notes = " ".join(text[text.index("**Plans 121 and 122, live"):text.index("## What comes next")].split())
        for part in ("no message holds a `cache_write` beside an equal `cache_write_1h`", "kept 15 records in all",
                     "keeps one record, its first", "The page then read $885.62", "the USD does not change",
                     "show 0 tool calls"):
            self.assertIn(part, notes)
        section = " ".join(what_comes_next(text).split())  # both items were done in plan 133
        self.assertIn("`check` keeping the handback", section)
        self.assertIn("a restarted child's cost summed over its sessions", section)

    def test_plan_123_keeps_the_report_blocks_parts_and_what_comes_next(self):
        """s1.docs.handover (plan 123): its row names the three children (#280-#282) and the parts of the report block;
        its notes say where each part lives, why two children were sent back, and what runs live after the merge;
        next item 3 says how more report tools are added."""
        text = read_handover()
        self.assertIn("| #280-#282 | Plan 123", text)
        row = text[text.index("| #280-#282 | Plan 123"):]
        row = row[:row.index("\n")]
        for part in ("`utils/report/page.py`", "`utils/report/templates/mr_cost.html`", "`utils/ledger/costrange.collect(port, start, end, memory)`",
                     "`run(\"report\", \"mr_cost\", {from, to, slug})`", "`ledger.cost_report` and `utils/ledger/costpage.py` are gone"):
            self.assertIn(part, row)
        notes = " ".join(text[text.index("**Plan 123, the report block"):text.index("## What comes next")].split())
        for part in ("filled by code from a predefined HTML file, never by the model", "one template per tool",
                     "a contract written into both cards", "now one pass", "showed the range in milliseconds",
                     "republished to the user's artifact behind its password"):
            self.assertIn(part, notes)
        section = " ".join(what_comes_next(text).split())
        for part in ("more report tools, each one data function beside its owner and one template",):
            self.assertIn(part, section)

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

if __name__ == "__main__":
    unittest.main()
