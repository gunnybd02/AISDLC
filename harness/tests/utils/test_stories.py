"""stories (utils/orchestra/stories.py): one row per child of a plan with its story in order, its working time and its cost,
read from the ledger only; the page is filled from templates/children.html by utils/report/page.py."""
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from harness.assemble.engine.ports import LedgerPort
from harness.tests.e2e import copy_tree
from harness.tests.utils.test_costrange import D1, SONNET
from harness.utils.ledger import childcost, costrange
from harness.utils.ledger.store import note
from harness.utils.orchestra import stories
from harness.utils.report import page

MIN = 60000
T0 = D1  # 2026-01-01 00:00 UTC
STORY = (  # plan, name, state, round, sid, model, at
    (136, "alpha", "pending", 0, "", "", T0),
    (136, "alpha", "running", 0, "s1", SONNET, T0 + 1 * MIN),
    (136, "alpha", "handed back", 0, "s1", SONNET, T0 + 11 * MIN),
    (136, "alpha", "running", 1, "s2", SONNET, T0 + 20 * MIN),
    (136, "alpha", "accepted", 1, "s2", SONNET, T0 + 30 * MIN),
    (136, "beta", "pending", 0, "", "", T0 + 5 * MIN),
    (137, "gamma", "pending", 0, "", "", T0),
)


def children_fill(con, rec):
    """Plan 136: alpha (worked 20 minutes in two stretches, sent back once, a platform record of 2.5 USD) and beta (never
    started); plan 137 holds gamma, which is no child of 136."""
    for i, (plan, name, state, rnd, sid, model, at) in enumerate(STORY):
        con.execute("INSERT INTO pl_children (uid, plan_id, name, unit, state, round, sid, model, goal, ac, at) "
                    "VALUES (?, ?, ?, 'u', ?, ?, ?, ?, '', '', ?)", (f"c{i}", plan, name, state, rnd, sid, model, at))
    note(con, childcost.KIND, "136/alpha", "cost",
         json.dumps({"tokens": {SONNET: {"input": 1000000}}, "cost_usd": 2.5}), None, T0 + 40 * MIN)


class StoriesTest(unittest.TestCase):
    def setUp(self):
        self.port = LedgerPort(copy_tree(self))
        self.port.write(children_fill)

    def row(self, data, name):
        return next(c for c in data["children"] if c["name"] == name)

    def test_p138_childpage_ac2_one_row_per_child_with_its_story_rows_in_order(self):
        """p138.childpage.ac2: AC2: one row per child (name, model, last state, rounds, UTC times, working minutes, USD) with
        its story rows in order."""
        data = stories.collect(self.port, 136)
        self.assertEqual([c["name"] for c in data["children"]], ["alpha", "beta"])  # gamma is plan 137's
        alpha = self.row(data, "alpha")
        self.assertEqual((alpha["model"], alpha["state"], alpha["rounds"]), (SONNET, "accepted", 1))
        self.assertEqual((alpha["first"], alpha["last"]), ("2026-01-01 00:00 UTC", "2026-01-01 00:30 UTC"))
        self.assertEqual(alpha["minutes"], 20.0)
        self.assertEqual(alpha["usd"], 2.5)
        self.assertEqual([s["state"] for s in alpha["story"]],
                         ["pending", "running", "handed back", "running", "accepted"])  # in order, each row once
        self.assertEqual([s["round"] for s in alpha["story"]], [0, 0, 0, 1, 1])
        self.assertEqual(alpha["story"][1]["at"], "2026-01-01 00:01 UTC")
        beta = self.row(data, "beta")
        self.assertEqual((beta["state"], beta["model"], beta["minutes"], beta["usd"]), ("pending", "", 0.0, 0.0))
        self.assertEqual((data["count"], data["minutes"], data["usd"]), (2, 20.0, 2.5))
        html = page.render("children", data)  # the rows reach the page in the same order
        story = html[html.index("<h2>alpha</h2>"):]  # alpha's story table, after its heading
        self.assertLess(story.index("<td>handed back</td>"), story.index("<td>accepted</td>"))
        self.assertLess(story.index("<td>pending</td>"), story.index("<td>running</td>"))
        self.assertIn("<td>20.0</td>", html)
        self.assertIn("$2.5000", html)

    def test_p138_childpage_ac3_collect_reads_the_story_worked_and_kid_cost_and_writes_nothing(self):
        """p138.childpage.ac3: AC3: collect(port, plan) in utils/orchestra/stories.py reads pl_children, costrange.worked and
        kid_cost, writes nothing."""
        def counts():
            return [self.port.rows(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] for t in ("pl_children", "pl_notes", "pl_turns")]

        before = counts()
        real_worked, real_kid = costrange.worked, costrange.kid_cost
        with mock.patch.object(costrange, "worked", wraps=real_worked) as worked, \
                mock.patch.object(costrange, "kid_cost", wraps=real_kid) as kid:
            stories.collect(self.port, 136)
        self.assertEqual(worked.call_count, 2)  # one per child of the plan
        self.assertEqual(kid.call_count, 2)
        self.assertEqual(counts(), before)
        with mock.patch.object(self.port, "write", side_effect=AssertionError("collect must not write")):
            stories.collect(self.port, 136)
        self.assertEqual(stories.collect(self.port, 999)["children"], [])  # a plan with no story has no rows

    def test_p138_childpage_ac4_the_page_is_filled_from_the_template_and_no_html_is_built_in_python(self):
        """p138.childpage.ac4: AC4: the page is filled from harness/utils/report/templates/children.html by utils/report/page.py:
        no HTML built in Python."""
        template = Path(page.TEMPLATES / "children.html")
        self.assertTrue(template.is_file())
        html = page.render("children", stories.collect(self.port, 136))
        self.assertIn("<h2>alpha</h2>", html)
        self.assertIn("Children of plan 136", html)
        self.assertNotIn("{{", html)  # every hole filled, every each-block repeated
        self.assertNotIn("<!--each", html)
        source = Path(stories.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"<(html|table|tr|td|th|div|h[1-6]|body)[\s>]", source))  # no tag in Python

    def test_p138_childpage_ac4_a_key_the_template_names_and_the_data_lacks_is_refused(self):
        """p138.childpage.ac4: AC4 (the filler's own check): a key the template names and the data lacks is refused, naming
        it, so a page never shows a blank for a missing value."""
        with self.assertRaises(page.PageError) as caught:
            page.render("children", {"title": "t"})
        self.assertIn("'plan'", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
