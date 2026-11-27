"""The mr_cost data for a time range (utils/ledger/costrange.py): a parent's cost in range, a child's record spread over
the time it worked, the memory joined from Drive copies, and the shape of the data."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.ledger import childcost, costrange, join
from harness.utils.ledger.store import note
from harness.utils.orchestra import crew

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"
DAY = 86400000
D1, D2 = 1767225600000, 1767225600000 + DAY  # 2026-01-01 and 2026-01-02, UTC midnight
ROW = ("mr", "date", "title", "mode", "plan", "child", "task", "p_in", "p_out", "p_read", "p_write", "p_tools", "p_usd",
       "c_in", "c_out", "c_read", "c_write", "c_tools", "c_usd", "usd")


def fill(con, rec, scale=1):
    """Plan 10 (one child, kid) with an MR; opus tokens on day 1 and day 2; kid began on day 2 with a platform record."""
    con.execute("INSERT INTO pl_plan_events (plan_id, n, sid, event, rev, ref, mirrored, at) VALUES ('pd-a', 1, 's', 'approved', 1, 10, 0, ?)", (D1,))
    con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                "VALUES ('k', 10, 'kid', 'u', 'running', 0, '', '', '', '', ?)", (D2 + 1000,))
    note(con, "mr.merged", "1", "m", json.dumps({"title": "The Plan", "at": D1 + 5, "plan": 10}), None, D1 + 5)
    note(con, "mr.merged", "2", "m", json.dumps({"title": "Kid Work", "at": D2 + 5, "plan": 10, "child": "kid"}), None, D2 + 5)
    con.execute("INSERT INTO pl_turns (sid, n, plan_id, started_at) VALUES ('sp', 1, 10, ?)", (D1,))
    for i, (kind, n, at) in enumerate((("input", 1000000, D1 + 10), ("output", 100000, D1 + 20), ("input", 500000, D2 + 10))):
        con.execute("INSERT INTO pl_usage (sid, message_id, token_type, tokens, model, file, turn, at) VALUES ('sp', ?, ?, ?, ?, 'f', 1, ?)",
                    (f"m{i}", kind, n * scale, OPUS, at))
    for i, at in enumerate((D1 + 30, D2 + 30, D2 + 40)):
        con.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, uid) VALUES ('sp', '', 'Bash', '', ?, 10, ?)", (at, f"t{i}"))
    note(con, childcost.KIND, "10/kid", "cost", json.dumps({"tokens": {SONNET: {"input": 1000000, "output": 100000}}, "cost_usd": 3.5}), None, D2 + 2000)
    handback = {"from": "kid", "body": 'Done.\n\nUsage: {"tokens": {"%s": {"input": 1}}, "toolCalls": 7}' % SONNET}
    note(con, "child.comment", "c1", "kid", json.dumps(handback), None, D2 + 3000)


class CostRangeTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.write(fill)

    def by_mr(self, data):
        return {r["mr"] or r["title"]: r for r in data["rows"]}

    def story(self, *rows):
        """Give kid this story instead: rows of (state, at)."""
        def write(con, rec):
            con.execute("DELETE FROM pl_children WHERE name = 'kid'")
            for i, (state, at) in enumerate(rows):
                con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                            "VALUES (?, 10, 'kid', 'u', ?, 0, '', '', '', '', ?)", (f"k{i}", state, at))
        self.port.write(write)

    def test_p123_ac1_collect_gives_the_data_for_the_utc_range(self):
        """p123.costrange.ac1: AC1: costrange.collect(port, start, end) gives the mr_cost data for UTC times start to end in
        ms, with no model."""
        data = costrange.collect(self.port, D1, D2 + DAY - 1)
        self.assertEqual((data["from_ms"], data["to_ms"]), (D1, D2 + DAY - 1))
        self.assertEqual((data["from"], data["to"]), ("2026-01-01 00:00 UTC", "2026-01-02 23:59 UTC"))  # UTC text, not ms
        self.assertEqual(sorted(self.by_mr(data)), ["1", "2"])
        self.assertAlmostEqual(data["usd"], 4.0 + 2.0 + 2.0 + 3.5)  # opus 4/m in, 20/m out; kid's record cost 3.5
        self.assertEqual(costrange.collect(self.port, D2 + DAY, D2 + 2 * DAY)["rows"], [])

    def test_p123_ac2_a_parents_tokens_count_only_when_spent_in_range(self):
        """p123.costrange.ac2: AC2: a parent's tokens count only when spent in range (each message's time), a row is listed
        when it has cost in range."""
        day1 = self.by_mr(costrange.collect(self.port, D1, D1 + DAY - 1))
        self.assertEqual(sorted(day1), ["1"])  # the second MR has no cost on day 1 (its child began on day 2)
        self.assertEqual((day1["1"]["p_in"], day1["1"]["p_out"], day1["1"]["p_tools"]), (1000000, 100000, 1))
        self.assertAlmostEqual(day1["1"]["p_usd"], 6.0)
        day2 = self.by_mr(costrange.collect(self.port, D2, D2 + DAY - 1))
        self.assertEqual((day2["1"]["p_in"], day2["1"]["p_out"], day2["1"]["p_tools"]), (500000, 0, 2))
        self.assertAlmostEqual(day2["1"]["p_usd"], 2.0)

    def test_p123_ac3_a_child_counts_whole_when_its_session_began_in_range(self):
        """p123.costrange.ac3: AC3: a child counts with its whole platform record when its session began in range, its tool
        calls as cost_report gives."""
        day2 = self.by_mr(costrange.collect(self.port, D2, D2 + DAY - 1))["2"]
        self.assertEqual((day2["c_in"], day2["c_out"], day2["c_tools"]), (1000000, 100000, 7))
        self.assertAlmostEqual(day2["c_usd"], 3.5)
        self.assertEqual(costrange.collect(self.port, D1, D1 + DAY - 1)["child_usd"], 0)  # it began on day 2

    def test_p123_ac4_memory_true_reads_the_memory_not_the_live_ledger(self):
        """p123.costrange.ac4: AC4: with memory true it reads the memory that ledger.join made from Drive copies, not the
        live ledger."""
        with self.assertRaises(Exception):
            costrange.collect(self.port, D1, D2, memory=True)  # no memory yet
        con = join.opened(join.memory_of(self.port.path))
        try:
            con.row_factory = None
            con.execute("BEGIN")
            fill(con, None, scale=2)
            con.commit()
        finally:
            con.close()
        live = costrange.collect(self.port, D1, D1 + DAY - 1)
        mem = costrange.collect(self.port, D1, D1 + DAY - 1, memory=True)
        self.assertAlmostEqual(live["parent_usd"], 6.0)
        self.assertAlmostEqual(mem["parent_usd"], 12.0)

    def test_p123_ac5_the_data_holds_totals_rows_and_days(self):
        """p123.costrange.ac5: AC5: mr_cost data holds title, from, to, count, parent_usd, child_usd, usd, rows, days
        (day, parent_usd, child_usd, usd)."""
        data = costrange.collect(self.port, D1, D2 + DAY - 1)
        self.assertEqual(set(data), {"title", "from", "to", "from_ms", "to_ms", "count", "parent_usd", "child_usd", "usd", "rows", "days"})
        self.assertEqual(data["count"], len(data["rows"]))
        self.assertAlmostEqual(data["usd"], data["parent_usd"] + data["child_usd"])
        self.assertEqual([d["day"] for d in data["days"]], ["2026-01-01", "2026-01-02"])
        self.assertEqual(set(data["days"][0]), {"day", "parent_usd", "child_usd", "usd"})
        self.assertAlmostEqual(data["days"][0]["parent_usd"], 6.0)
        self.assertAlmostEqual(data["days"][1]["child_usd"], 3.5)
        self.assertAlmostEqual(sum(d["usd"] for d in data["days"]), data["usd"])

    def test_p123_ac6_a_row_holds_its_fields(self):
        """p123.costrange.ac6: AC6: a row holds mr, date, title, mode, plan, child, task, p_ and c_ in, out, read, write,
        tools, usd, and usd."""
        row = self.by_mr(costrange.collect(self.port, D2, D2 + DAY - 1))["2"]
        self.assertEqual(set(row), set(ROW))
        self.assertEqual((row["date"], row["mode"], row["plan"], row["child"]), ("2026-01-02", "con", 10, "kid"))
        self.assertAlmostEqual(row["usd"], row["p_usd"] + row["c_usd"])
        self.assertEqual(row["task"], "kid work kid")  # lower case: the page filter lowers what the user types
        self.assertEqual((costrange.day(D2), costrange.day(0)), ("2026-01-02", ""))

    def test_s1_costrange_title_an_all_time_page_is_titled_up_to_its_end_day(self):
        """s1.costrange.title: with start 0 the title is 'MR cost up to <end day>'; a range keeps 'MR cost <from day> to
        <to day>' (plan 124: day(0) is empty, so the title read 'MR cost 0 to ...')."""
        self.assertEqual(costrange.collect(self.port, 0, D2 + DAY - 1)["title"], "MR cost up to 2026-01-02")
        self.assertEqual(costrange.collect(self.port, D1, D2 + DAY - 1)["title"], "MR cost 2026-01-01 to 2026-01-02")

    def test_s1_costrange_spread_a_childs_cost_splits_at_midnight_over_the_time_it_worked(self):
        """s1.costrange.spread: a child's cost is spread over its working stretches, cut at midnight UTC: each day and a
        range take their share, a wait between rounds takes none, and the shares add up to the whole (plan 125)."""
        hour = 3600000
        # works 23:00 to 01:00 across midnight (1 h each day), waits 01:00 to 03:00, works again 03:00 to 05:00 on day 2
        self.story(("pending", D2 - 3 * hour), ("running", D2 - hour), ("checked", D2 + hour), ("rejected", D2 + 3 * hour),
                   ("checked", D2 + 5 * hour), ("accepted", D2 + 6 * hour))
        self.assertEqual(costrange.worked(self.port, 10, "kid"), [(D2 - hour, D2 + hour), (D2 + 3 * hour, D2 + 5 * hour)])
        day1 = self.by_mr(costrange.collect(self.port, D1, D1 + DAY - 1))["2"]
        self.assertEqual((day1["c_in"], day1["c_out"], day1["c_tools"]), (250000, 25000, 2))  # a quarter of the work
        self.assertAlmostEqual(day1["c_usd"], 3.5 / 4)
        day2 = self.by_mr(costrange.collect(self.port, D2, D2 + DAY - 1))["2"]
        self.assertEqual((day2["c_in"], day2["c_out"], day2["c_tools"]), (750000, 75000, 5))
        self.assertAlmostEqual(day2["c_usd"], 3.5 * 3 / 4)
        both = costrange.collect(self.port, D1, D2 + DAY - 1)
        self.assertAlmostEqual(self.by_mr(both)["2"]["c_usd"], 3.5)  # the record, whole
        self.assertEqual([round(d["child_usd"], 6) for d in both["days"]], [0.875, 2.625])
        self.assertNotIn("2", self.by_mr(costrange.collect(self.port, D2 + hour, D2 + 3 * hour - 1)))  # the wait: no work
        self.assertEqual(costrange.shares([(D2 - hour, D2 + hour)], D2 - hour, D2 + hour - 1),
                         {"2026-01-01": 0.5, "2026-01-02": 0.5})

    def test_s1_costrange_instant_a_child_with_no_working_time_counts_whole_on_the_day_its_story_began(self):
        """s1.costrange.instant: a child with no working time keeps its whole cost on the day its story began, as before
        (plan 125); a child with no story has none."""
        self.story(("pending", D2 + 1000))
        self.assertEqual(costrange.worked(self.port, 10, "kid"), [(D2 + 1000, D2 + 1000)])
        self.assertEqual(costrange.worked(self.port, 10, "nobody"), [])
        self.assertAlmostEqual(self.by_mr(costrange.collect(self.port, D2, D2 + DAY - 1))["2"]["c_usd"], 3.5)
        self.assertEqual(costrange.collect(self.port, D1, D1 + DAY - 1)["child_usd"], 0)
        self.story(("running", D2 + 1000))  # still running: its stretch ends where it starts
        self.assertEqual(costrange.shares(costrange.worked(self.port, 10, "kid"), D2, D2 + DAY - 1), {"2026-01-02": 1.0})

    def test_s1_costrange_handback_ends_a_handback_row_ends_a_work_stretch(self):
        """s1.costrange.handback-ends: a 'handed back' row ends a work stretch: the wait from the handback to the parent's
        check is not work (plan 126: the doorbell adds the row at the comment's GitHub time)."""
        hour = 3600000
        # works 22:00 to 23:00 on day 1, hands back at 23:00; the parent checks at 01:00 on day 2
        self.story(("running", D2 - 2 * hour), (crew.HANDED_BACK, D2 - hour), ("checked", D2 + hour), ("accepted", D2 + 2 * hour))
        self.assertEqual(costrange.worked(self.port, 10, "kid"), [(D2 - 2 * hour, D2 - hour)])
        days = costrange.collect(self.port, D1, D2 + DAY - 1)["days"]
        self.assertEqual([(d["day"], round(d["child_usd"], 6)) for d in days], [("2026-01-01", 3.5), ("2026-01-02", 0.0)])
        self.story(("running", D2 - 2 * hour), ("checked", D2 + hour))  # no handback row: the stretch runs to the check
        self.assertEqual(costrange.shares(costrange.worked(self.port, 10, "kid"), D1, D2 + DAY - 1),
                         {"2026-01-01": 2 / 3, "2026-01-02": 1 / 3})


if __name__ == "__main__":
    unittest.main()
