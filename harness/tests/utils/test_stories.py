"""utils/orchestra/stories.py: the children's stories of a plan, the data of the children page (plan 136, childpage)."""
import json
import unittest

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.utils.ledger import childcost, costrange
from harness.utils.ledger.store import note
from harness.utils.orchestra import stories
from harness.utils.report import page

OPUS, SONNET = "claude-opus-5-5", "claude-sonnet-5-5"
MIN = 60000
T0 = 1767225600000  # 2026-01-01 00:00 UTC


def fill(con, rec):
    """Plan 10: kid went pending, ran (round 0), was handed back, ran again (round 1) and was accepted: 60 + 30 working
    minutes; kid's platform record costs 3.5 USD. other is still running with no next row (no working time, no record,
    its usage priced at list: none). Plan 11 has one child, far, that plan 10 must not show."""
    rows = [("kid", "pending", 0, "", T0, 10), ("kid", "running", 0, SONNET, T0 + 1 * MIN, 10),
            ("kid", "handed back", 0, "", T0 + 61 * MIN, 10), ("kid", "running", 1, SONNET, T0 + 121 * MIN, 10),
            ("kid", "accepted", 1, "", T0 + 151 * MIN, 10), ("other", "running", 0, OPUS, T0 + 10 * MIN, 10),
            ("far", "running", 0, "", T0 + 5 * MIN, 11)]
    for i, (name, state, rnd, model, at, plan) in enumerate(rows):
        con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                    "VALUES (?, ?, ?, 'u', ?, ?, '', ?, '', '', ?)", (f"u{i}", plan, name, state, rnd, model, at))
    note(con, childcost.KIND, "10/kid", "cost", json.dumps({"tokens": {SONNET: {"input": 1000000}}, "cost_usd": 3.5}), None, T0 + 2 * MIN)


class ReadOnly:
    """A ledger port that reads and fails on any write: collect must never write."""

    def __init__(self, port):
        self.port = port
        self.path = port.path

    def rows(self, sql, args=()):
        return self.port.rows(sql, args)

    def write(self, *args, **kwargs):
        raise AssertionError("collect wrote to the ledger")


class StoriesTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.write(fill)

    def test_p136_childpage_ac2_one_row_per_child_with_its_story_rows_in_order(self):
        """p136.childpage.ac2: AC2: one row per child (name, model, last state, rounds, UTC times, working minutes, USD) with
        its story rows in order."""
        data = stories.collect(self.port, 10)
        self.assertEqual([c["name"] for c in data["children"]], ["kid", "other"])  # plan 10 only: far is plan 11's
        self.assertEqual(data["count"], 2)
        kid = data["children"][0]
        self.assertEqual(kid["model"], SONNET)
        self.assertEqual(kid["last_state"], "accepted")
        self.assertEqual(kid["rounds"], 1)
        self.assertEqual(kid["first"], costrange.stamp(T0))  # UTC text
        self.assertEqual(kid["last"], costrange.stamp(T0 + 151 * MIN))
        self.assertEqual(kid["minutes"], 90.0)  # 60 running round 0, 30 running round 1
        self.assertEqual(kid["usd"], 3.5)  # the platform's record
        self.assertEqual([r["what"] for r in kid["story"]], ["pending", "running", "handed back", "running", "accepted"])
        self.assertEqual([r["rnd"] for r in kid["story"]], [0, 0, 0, 1, 1])
        other = data["children"][1]
        self.assertEqual((other["last_state"], other["rounds"], other["minutes"], other["usd"]), ("running", 0, 0.0, 0.0))
        self.assertEqual(data["total_usd"], 3.5)
        self.assertEqual(data["total_minutes"], 90.0)

    def test_p136_childpage_ac3_collect_reads_the_story_and_the_costs_and_writes_nothing(self):
        """p136.childpage.ac3: AC3: collect(port, plan) in utils/orchestra/stories.py reads pl_children, costrange.worked and
        kid_cost, writes nothing."""
        before = self.port.rows("SELECT COUNT(*) AS n FROM pl_children")[0]["n"]
        data = stories.collect(ReadOnly(self.port), 10)  # any write would raise
        self.assertEqual(data["count"], 2)
        self.assertEqual(self.port.rows("SELECT COUNT(*) AS n FROM pl_children")[0]["n"], before)
        source = open(stories.__file__, encoding="utf-8").read()
        for reader in ("pl_children", "costrange.worked", "costrange.kid_cost"):
            self.assertIn(reader, source)
        self.assertNotIn(".write(", source)  # the module writes nothing

    def test_p136_childpage_ac4_the_page_is_filled_by_the_template_and_python_builds_no_html(self):
        """p136.childpage.ac4: AC4: the page is filled from harness/utils/report/templates/children.html by utils/report/page.py:
        no HTML built in Python."""
        data = stories.collect(self.port, 10)
        html = page.render("children", data)
        self.assertIn("<table>", html)  # the template's table
        self.assertIn("kid", html)
        self.assertIn("$3.5000", html)
        self.assertIn("handed back", html)
        source = open(stories.__file__, encoding="utf-8").read()
        for tag in ("<tr", "<td", "<li", "<table", "<html", "<ol"):
            self.assertNotIn(tag, source)
        self.assertIn("<!--each children-->", open(page.TEMPLATES / "children.html", encoding="utf-8").read())

    def test_p136_childpage_ac5_a_plan_with_no_children_is_refused_naming_its_number(self):
        """p136.childpage.ac5: AC5: a plan with no children is refused, naming its number."""
        with self.assertRaises(ValueError) as caught:
            stories.collect(self.port, 99)
        self.assertIn("plan 99", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
