"""The MR cost report (utils/ledger/costs.py): one row per merged MR, a plan's own cost once, the links of an MR to its
plan, a child's tokens from its handback or a kept copy, and the rows the report.mr_cost page is made from."""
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

    def test_s1_costs_desk_an_mr_kept_with_a_revisions_id_links_to_the_plan_of_its_desk(self):
        """s1.costs.desk: an MR whose note names a revision's id links to the plan of its desk id: the note's desk comes
        before its plan id (plan 128: #285 was kept as 127, rev 2's id of plan 126, and had no row)."""
        self.port.write(lambda con, rec: note(con, "mr.merged", "6", "m", json.dumps(
            {"title": "after a revision", "at": 3500, "plan": 11, "desk": "pd-a"}), None, 3500))  # 11: no plan's number
        rows = costs.report(self.port)
        by = {r["mr"]: r for r in rows if r["mr"]}
        self.assertEqual((by["6"]["plan"], by["6"]["via"]), (10, "note"))
        self.assertGreater(by["6"]["parent"]["usd"], 0)  # plan 10's own cost is on its last MR, #6
        self.assertNotIn(11, {r["plan"] for r in rows})
        self.assertNotIn("plan 10 (no MR)", {r["title"] for r in rows})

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

    def test_p119_ac2_merged_pull_requests_are_read_from_github_and_kept_once_each(self):
        """p119.costpage.ac2: AC2: cost_report reads the repository's merged pull requests from GitHub and keeps each
        once as a mr.merged note."""
        calls = []

        def github(method, path, fields=None):
            calls.append((method, path))
            return [{"number": 50, "title": "[p20] more", "merged_at": "2026-11-26T08:00:00Z", "head": {"ref": "orch/p20/kid2"}},
                    {"number": 51, "title": "open one", "merged_at": None, "head": {"ref": "x"}},
                    {"number": 3, "title": "known", "merged_at": "2026-11-26T09:00:00Z", "head": {"ref": "y"}}]

        self.assertEqual(costs.import_merged(self.port, "o/r", github), ["50"])
        self.assertEqual(costs.import_merged(self.port, "o/r", github), [])  # once each
        self.assertEqual(calls[0], ("GET", "repos/o/r/pulls"))
        notes = self.port.rows("SELECT target, key FROM pl_notes WHERE kind = 'mr.merged' AND target = 'o/r'")
        self.assertEqual([(n["target"], n["key"]) for n in notes], [("o/r", "50")])
        by = {r["mr"]: r for r in costs.report(self.port) if r["mr"]}
        self.assertEqual((by["50"]["plan"], by["50"]["child"], by["50"]["mode"]), (20, "kid2", "con"))
        self.assertEqual(by["3"]["child"], "kid1")  # the number already noted is left as it was
        self.assertNotIn("51", by)

    def test_p119_ac3_a_row_holds_the_tokens_and_calls_of_turns_tied_to_no_plan(self):
        """p119.costpage.ac3: AC3: a row holds the parent tokens and tool calls of turns tied to no plan."""
        def more(con, rec):
            con.execute("INSERT INTO pl_turns (sid, n, plan_id, started_at) VALUES ('sq', 1, NULL, 100)")
            con.execute("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) "
                        "VALUES ('sq', 'q1', 'input', 250000, ?, 'f', 1, 1)", (OPUS,))
            for i in range(2):
                con.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) "
                            "VALUES ('sq', '', 'Bash', '', 1, NULL, ?)", (f"n{i}",))
        self.port.write(more)
        loose = [r for r in costs.report(self.port) if r["plan"] is None and not r["mr"]]
        self.assertEqual(len(loose), 1)
        self.assertEqual(loose[0]["parent"]["tokens"], {"input": 250000})
        self.assertEqual(loose[0]["parent"]["toolCalls"], 2)
        self.assertAlmostEqual(loose[0]["usd"], 1.0)

    def test_list_prices_split_by_token_type(self):
        self.assertAlmostEqual(costs.price(OPUS, "cache_write") * 1e6, 4.0 * 1.25)
        self.assertEqual(costs.price("unknown-model", "input"), 0.0)
        self.assertEqual(usage.LIST_PRICES[OPUS][2], 0.2)

    def test_p120_ac2_ac3_cache_write_1h_and_the_long_card_in_cost_report(self):
        self.assertAlmostEqual(costs.price(OPUS, "cache_write_1h") * 1e6, 8.0)
        self.assertAlmostEqual(costs.price(OPUS, "cache_write") * 1e6, 5.0)
        self.assertAlmostEqual(costs.price("claude-haiku-5-5:long", "input") * 1e6, 0.50)
        self.assertAlmostEqual(costs.price("claude-haiku-5-5:long", "output") * 1e6, 2.50)
        use = {"tokens": {OPUS: {"cache_write": 1000000, "cache_write_1h": 1000000}}, "toolCalls": 0}
        self.assertAlmostEqual(costs.totals(use)["usd"], 13.0)

    def test_s1_costs_cachewrite_a_rows_cache_write_count_holds_its_one_hour_writes(self):
        """s1.costs.cachewrite (plan 122): the page shows four token types, so a row's cache-write count holds its 1-hour
        writes too, and its USD still prices them at 2 times the input price (5-minute writes at 1.25 times)."""
        only_hour = costs.totals({"tokens": {OPUS: {"cache_write_1h": 1000000}}, "toolCalls": 2})
        self.assertEqual(only_hour["tokens"], {"cache_write": 1000000})
        self.assertAlmostEqual(only_hour["usd"], 8.0)  # opus 5.5: 4 per million in, 2 times for 1 hour
        both = costs.totals({"tokens": {OPUS: {"cache_write": 1000000, "cache_write_1h": 1000000},
                                        SONNET: {"cache_write_1h": 500000, "input": 10}}, "toolCalls": 0})
        self.assertEqual(both["tokens"], {"cache_write": 2500000, "input": 10})
        self.assertAlmostEqual(both["usd"], 5.0 + 8.0 + 2.0 + 0.00002)  # sonnet 5.5: 2 per million in, 1 hour 4
        self.assertNotIn("cache_write_1h", both["tokens"])


if __name__ == "__main__":
    unittest.main()
