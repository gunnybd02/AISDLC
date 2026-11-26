"""The MR cost report (utils/ledger/costs.py): one row per merged MR, a plan's own cost once, the links of an MR to its
plan, a child's tokens from its handback or a kept copy, and the page the ledger.cost_report action writes."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.mcp import caller
from harness.utils.ledger import costs, usage
from harness.utils.ledger.store import note

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"


def line(use):
    return "Usage: " + json.dumps(use, sort_keys=True)


class CostsTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        self.folder = tree(self, {})
        self.port.write(self.fill)

    def fill(self, con, rec):
        def event(desk, n, name, ref, at):
            con.execute("INSERT INTO pl_plan_events (plan_id, n, sid, event, rev, ref, mirrored, at) "
                        "VALUES (?, ?, 's', ?, 1, ?, 0, ?)", (desk, n, name, ref, at))

        def merged(number, at, **body):
            note(con, "mr.merged", str(number), "m", json.dumps({"title": body.pop("title", f"MR {number}"), "at": at, **body}),
                 None, at)

        event("pd-a", 1, "approved", 10, 1000)  # plan 10: no children, delivered at 4000
        event("pd-a", 2, "delivered", 10, 4000)
        event("pd-b", 1, "approved", 20, 5000)  # plan 20: two children
        event("pd-c", 1, "approved", 30, 8000)  # plan 30: no MR at all
        for name in ("kid1", "kid2"):
            con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                        "VALUES (?, 20, ?, 'u', 'running', 0, '', '', '', '', 5100)", (name + "u", name))
        merged(1, 2000, plan=10)  # linked by its note
        merged(2, 3000, title="[p10] fix: it")  # linked by its [p10] tag
        merged(3, 6000, plan=20, child="kid1")  # a child's MR
        merged(4, 7000, title="the plan's own")  # no note plan, no tag: the plan open at 7000 is 20
        merged(5, 5500, title="before it")  # the plan open at 5500 is 20, not 10 (ended)
        con.execute("INSERT INTO pl_turns (sid, n, plan_id, started_at) VALUES ('sp', 1, 10, 1500)")
        con.execute("INSERT INTO pl_turns (sid, n, plan_id, started_at) VALUES ('sp', 2, 20, 5200)")
        con.execute("INSERT INTO pl_turns (sid, n, plan_id, started_at) VALUES ('sp', 3, 30, 8100)")
        for turn, kind, n in ((1, "input", 1000000), (1, "output", 100000), (2, "input", 500000), (3, "cache_read", 2000000)):
            con.execute("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
                        "VALUES ('sp', ?, ?, ?, ?, 'f', ?, 1)", (f"m{turn}{kind}", kind, n, OPUS, turn))
        for i, plan_id in enumerate((10, 10, 10, 20)):
            con.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) "
                        "VALUES ('sp', '', 'Bash', '', 1, ?, ?)", (plan_id, f"t{i}"))
        handback = {"from": "kid1", "body": "Done.\n\n" + line({"tokens": {SONNET: {"input": 1000000, "output": 100000}}, "toolCalls": 7})}
        note(con, "child.comment", "c1", "kid1", json.dumps({"from": "someone", "body": line({"tokens": {SONNET: {"input": 9}}, "toolCalls": 1})}), None, 6100)
        note(con, "child.comment", "c2", "kid1", json.dumps(handback), None, 6200)

    def report(self):
        return {r["mr"] or r["title"]: r for r in costs.report(self.port)}

    def test_p116_ac1_one_row_per_merged_mr_with_mode_tokens_calls_and_list_price_usd(self):
        """p116.costreport.ac1: AC1: one row per merged MR, mode single, cha or con, with parent and child tokens, tool calls
        and USD at list prices."""
        rows = self.report()
        self.assertEqual(sorted(r["mr"] for r in costs.report(self.port) if r["mr"]), ["1", "2", "3", "4", "5"])
        self.assertEqual({k: r["mode"] for k, r in rows.items() if r["mr"]},
                         {"1": costs.SINGLE, "2": costs.SINGLE, "3": "con", "4": "cha", "5": "cha"})
        kid = rows["3"]["kid"]
        self.assertEqual(kid["tokens"], {"input": 1000000, "output": 100000})  # the child's own comment, not another's
        self.assertEqual(kid["toolCalls"], 7)
        self.assertAlmostEqual(kid["usd"], 2.0 + 1.0)  # sonnet 5.5: 2 per million in, 10 per million out
        self.assertEqual(rows["3"]["parent"]["tokens"], {})
        parent = rows["2"]["parent"]
        self.assertEqual(parent["tokens"], {"input": 1000000, "output": 100000})
        self.assertEqual(parent["toolCalls"], 3)
        self.assertAlmostEqual(parent["usd"], 4.0 + 2.0)  # opus 5.5: 4 per million in, 20 per million out
        self.assertAlmostEqual(rows["3"]["usd"], 3.0)

    def test_p116_ac2_a_plans_parent_cost_counts_once_on_its_last_mr_and_others_get_rows(self):
        """p116.costreport.ac2: AC2: a plan's parent cost counts once, on its last MR; plans and children with no MR get
        rows of their own."""
        rows = costs.report(self.port)
        by = {r["mr"]: r for r in rows if r["mr"]}
        self.assertEqual(by["1"]["parent"]["tokens"], {})  # plan 10 has two MRs: only the last carries the cost
        self.assertEqual(by["2"]["parent"]["tokens"], {"input": 1000000, "output": 100000})
        self.assertEqual(by["5"]["parent"]["tokens"], {})  # plan 20: its last own MR is #4, not the child's #3
        self.assertEqual(by["3"]["parent"]["tokens"], {})
        self.assertEqual(by["4"]["parent"]["tokens"], {"input": 500000})
        own = {r["title"]: r for r in rows if not r["mr"]}
        self.assertEqual(sorted(own), ["kid2 (no MR)", "plan 30 (no MR)"])
        self.assertEqual(own["plan 30 (no MR)"]["parent"]["tokens"], {"cache_read": 2000000})
        self.assertEqual(own["kid2 (no MR)"]["mode"], "con")
        total = sum(r["parent"]["usd"] for r in rows)
        self.assertAlmostEqual(total, 6.0 + 2.0 + 0.4)  # plan 10 once, plan 20 once, plan 30 once

    def test_p116_ac3_an_mr_is_linked_by_its_note_else_its_name_tag_else_the_plan_open_then(self):
        """p116.costreport.ac3: AC3: an MR is linked by its mr.merged note, else its [pNNN] name: tag, else the plan open
        when it was made."""
        by = {r["mr"]: r for r in costs.report(self.port) if r["mr"]}
        self.assertEqual((by["1"]["plan"], by["1"]["via"]), (10, "note"))
        self.assertEqual((by["2"]["plan"], by["2"]["via"]), (10, "name"))
        self.assertEqual((by["4"]["plan"], by["4"]["via"]), (20, "open"))
        self.assertEqual((by["5"]["plan"], by["5"]["via"]), (20, "open"))  # plan 10 had ended

    def test_p116_ac4_child_tokens_come_from_the_last_handback_else_a_copy_given_once(self):
        """p116.costreport.ac4: AC4: child tokens come from its last handback's Usage line, else from copies given once
        and kept in the ledger."""
        self.assertEqual(costs.child_use(self.port, 20, "kid2"), None)
        copy = {"tokens": {SONNET: {"input": 500000}}, "toolCalls": 4}
        self.assertEqual(costs.keep_copies(self.port, {"20/kid2": copy, "kid1": copy}), ["20/kid2", "20/kid1"])
        self.assertEqual(costs.keep_copies(self.port, {"20/kid2": {"tokens": {SONNET: {"input": 1}}}}), [])  # given once
        self.assertEqual(costs.child_use(self.port, 20, "kid2"), copy)
        self.assertEqual(costs.child_use(self.port, 20, "kid1")["toolCalls"], 7)  # the handback wins over a copy
        self.assertEqual({r["title"]: r for r in costs.report(self.port)}["kid2 (no MR)"]["kid"]["tokens"], {"input": 500000})
        # a Usage line from before the type split counts its tokens at no price
        old = costs.split({"tokens": {SONNET: 5}, "toolCalls": 1})
        self.assertEqual(costs.totals(old), {"tokens": {"total": 5}, "toolCalls": 1, "usd": 0.0})

    def test_p116_ac6_the_page_goes_to_the_report_folder_with_no_plan_and_the_answer_gives_the_publish_calls(self):
        """p116.costreport.ac6: AC6: the page goes to .harness-export/report/ with no plan, loads assets/gate.js, the
        answer gives the publish calls."""
        answer = caller(self.claude_dir)("ledger", "cost_report", into=str(self.folder),
                                         copies={"20/kid2": {"tokens": {SONNET: {"input": 500000}}, "toolCalls": 4}})
        self.assertFalse(answer.is_error, answer.text)
        page = self.folder / ".harness-export" / "report" / "index.html"
        self.assertTrue(page.is_file())
        self.assertFalse((page.parent / "assets").exists())  # no gate.js: the artifact's own is the password gate
        text = page.read_text(encoding="utf-8")
        self.assertNotIn("gate.js", text)
        self.assertIn("data-show", text)
        self.assertIn("kid2 (no MR)", text)
        self.assertEqual(text.count("<tr data-mode="), 7)  # five MRs, plan 30 and kid2
        self.assertIn("mcp__claude-artifacts__publish_files", answer.text)
        self.assertIn(str(page), answer.text)
        self.assertNotIn('"as": "assets/gate.js"', answer.text)
        self.assertIn('"as": "index.html"', answer.text)
        self.assertIn("no password gate until its own assets/gate.js", answer.text)  # no slug: a new artifact
        self.assertIn("Copies kept for: 20/kid2", answer.text)
        again = caller(self.claude_dir)("ledger", "cost_report", into=str(self.folder), slug="abc-123")
        self.assertFalse(again.is_error, again.text)
        self.assertLess(again.text.index("get_artifact"), again.text.index("publish_files"))
        self.assertIn('"slug": "abc-123"', again.text)
        self.assertIn("base_version", again.text)
        self.assertNotIn("assets/gate.js\"", again.text.split("publish_files")[1])

    def test_p116_ac4_one_child_name_in_two_plans_gives_two_rows_each_with_its_own_usage(self):
        """p116.costreport.ac4: AC4: a child is keyed by plan and name (Usage line, kept copy): one child name in two
        plans gives two rows."""
        def more(con, rec):
            event = ("INSERT INTO pl_plan_events (plan_id, n, sid, event, rev, ref, mirrored, at) "
                     "VALUES ('pd-d', 1, 's', 'approved', 1, 40, 0, 9000)")
            con.execute(event)
            con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                        "VALUES ('k40', 40, 'kid1', 'u', 'running', 0, '', '', '', '', 9100)")
            note(con, "mr.merged", "6", "m", json.dumps({"title": "kid1: again", "at": 9500, "plan": 40, "child": "kid1"}), None, 9500)
            handback = {"from": "kid1", "body": line({"tokens": {SONNET: {"input": 3000000}}, "toolCalls": 2})}
            note(con, "child.comment", "c3", "kid1", json.dumps(handback), None, 9600)
        self.port.write(more)
        by = {r["mr"]: r for r in costs.report(self.port) if r["mr"]}
        self.assertEqual((by["3"]["plan"], by["3"]["child"]), (20, "kid1"))
        self.assertEqual((by["6"]["plan"], by["6"]["child"]), (40, "kid1"))
        self.assertEqual(by["3"]["kid"]["tokens"], {"input": 1000000, "output": 100000})  # not plan 40's line
        self.assertEqual(by["6"]["kid"]["tokens"], {"input": 3000000})
        self.assertEqual(costs.child_use(self.port, 20, "kid1")["toolCalls"], 7)
        # a copy is kept per plan and name; a bare name that two plans have is not taken
        copy = {"tokens": {SONNET: {"input": 7}}, "toolCalls": 1}
        self.assertEqual(costs.keep_copies(self.port, {"40/kid2": copy, "kid1": copy}), ["40/kid2"])
        self.assertEqual(costs.child_use(self.port, 40, "kid2"), copy)
        self.assertIsNone(costs.child_use(self.port, 20, "kid2"))

    def test_the_action_refuses_a_folder_that_is_not_one(self):
        answer = caller(self.claude_dir)("ledger", "cost_report", into=str(self.folder / "nope"))
        self.assertTrue(answer.is_error)

    def test_list_prices_split_by_token_type(self):
        self.assertAlmostEqual(costs.price(OPUS, "cache_write") * 1e6, 4.0 * 1.25)
        self.assertEqual(costs.price("unknown-model", "input"), 0.0)
        self.assertEqual(usage.LIST_PRICES[OPUS][2], 0.2)


if __name__ == "__main__":
    unittest.main()
