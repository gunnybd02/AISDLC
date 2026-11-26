"""The generic page filler (utils/report/page.py) and the MR cost page built on it (templates/mr_cost.html, mr_cost())."""
import json
import unittest
from pathlib import Path
from unittest import mock

from harness.tests import tree
from harness.utils.ledger.costpage import day
from harness.utils.report import mr_cost, page, render, write
from harness.utils.report.page import PageError


def totals(usd, tools=0, **tokens):
    """The totals of one cost, as costs.totals gives them."""
    return {"tokens": {"input": tokens.get("input", 0), "output": tokens.get("output", 0),
                       "cache_read": tokens.get("cache_read", 0), "cache_write": tokens.get("cache_write", 0)},
            "toolCalls": tools, "usd": usd}


def row(mr, at, parent_usd, kid_usd, child="", plan=None):
    """One row of costs.report."""
    return {"mr": mr, "title": f"MR {mr}", "mode": "cha" if child == "" else "con", "plan": plan, "child": child,
            "at": at, "parent": totals(parent_usd, 2, input=10, output=5, cache_read=7, cache_write=3),
            "kid": totals(kid_usd, 1, input=4), "usd": parent_usd + kid_usd}


DAY1, DAY2 = 1_800_000_000_000, 1_800_090_000_000  # two days, UTC


class PageTest(unittest.TestCase):
    def setUp(self):
        self.templates = tree(self, {})
        patch = mock.patch.object(page, "TEMPLATES", self.templates)
        patch.start()
        self.addCleanup(patch.stop)

    def template(self, name, text):
        path = self.templates / f"{name}.html"
        path.write_text(text, encoding="utf-8")

    def test_ac1_placeholders(self):
        """p123.pagefill.ac1: AC1: page.render(name, data) fills templates/<name>.html: {{key}} escaped, {{usd:key}} as
        $0.0000, {{int:key}} as a whole number."""
        self.template("t", "<p>{{name}}</p><b>{{usd:cost}}</b><i>{{int:n}}</i>")
        text = render("t", {"name": '<a & "b">', "cost": 0.5, "n": 3.7})
        self.assertEqual(text, "<p>&lt;a &amp; &quot;b&quot;&gt;</p><b>$0.5000</b><i>3</i>")

    def test_ac1_none_is_blank_and_real_template_fills(self):
        """p123.pagefill.ac1: AC1: a None value is blank."""
        self.template("t", "[{{plan}}]")
        self.assertEqual(render("t", {"plan": None}), "[]")

    def test_ac2_each_repeats(self):
        """p123.pagefill.ac2: AC2: <!--each key--> to <!--end key--> repeats per dict in data[key]; nothing when it is
        empty; the outer keys stay in scope inside it."""
        self.template("t", "<!--each rows-->[{{x}}{{title}}]<!--end rows-->")
        self.assertEqual(render("t", {"title": "T", "rows": [{"x": 1}, {"x": 2}]}), "[1T][2T]")
        self.assertEqual(render("t", {"title": "T", "rows": []}), "")

    def test_ac2_missing_key_raises_naming_it(self):
        """p123.pagefill.ac2: AC2: a key the data does not hold raises an error naming it, never a blank."""
        self.template("t", "<!--each rows-->{{x}}<!--end rows-->")
        with self.assertRaisesRegex(PageError, "rows"):
            render("t", {})
        self.template("u", "{{missing}}")
        with self.assertRaisesRegex(PageError, "missing"):
            render("u", {})
        self.template("v", "{{usd:cost}}")
        with self.assertRaisesRegex(PageError, "cost"):
            render("v", {})

    def test_ac3_write_page_and_data(self):
        """p123.pagefill.ac3: AC3: page.write(name, data, into) writes <name>.html and <name>.json (the data) in
        .harness-export/report of into."""
        self.template("t", "<p>{{title}}</p>")
        into = tree(self, {})
        data = {"title": "Tiếng Việt", "n": 2}
        html_path = write("t", data, into)
        folder = Path(into).resolve() / ".harness-export" / "report"
        self.assertEqual(html_path, folder / "t.html")
        self.assertEqual(html_path.read_text(encoding="utf-8"), "<p>Tiếng Việt</p>")
        self.assertEqual(json.loads((folder / "t.json").read_text(encoding="utf-8")), data)

    def test_ac5_mr_cost_data(self):
        """p123.pagefill.ac5: AC5: mr_cost data holds title, from, to, count, parent_usd, child_usd, usd, rows, days
        (day, parent_usd, child_usd, usd)."""
        data = mr_cost([row(1, DAY1, 1.0, 0.5), row(2, DAY2, 2.0, 0.25, child="kid", plan=3)], "Cost")
        self.assertEqual(data["title"], "Cost")
        self.assertEqual((data["from"], data["to"]), (day(DAY1), day(DAY2)))
        self.assertEqual(data["count"], 2)
        self.assertAlmostEqual(data["parent_usd"], 3.0)
        self.assertAlmostEqual(data["child_usd"], 0.75)
        self.assertAlmostEqual(data["usd"], 3.75)
        self.assertEqual(len(data["rows"]), 2)
        self.assertEqual(data["days"], [
            {"day": day(DAY1), "parent_usd": 1.0, "child_usd": 0.5, "usd": 1.5},
            {"day": day(DAY2), "parent_usd": 2.0, "child_usd": 0.25, "usd": 2.25},
        ])

    def test_ac6_row_keys(self):
        """p123.pagefill.ac6: AC6: a row holds mr, date, title, mode, plan, child, task, p_ and c_ in, out, read, write,
        tools, usd, and usd."""
        data = mr_cost([row(7, DAY1, 1.0, 0.5, child="kid", plan=4)])
        got = data["rows"][0]
        expected = {"mr", "date", "title", "mode", "plan", "child", "task", "usd"}
        expected |= {p + k for p in ("p_", "c_") for k in ("in", "out", "read", "write", "tools", "usd")}
        self.assertEqual(set(got), expected)
        self.assertEqual(got["date"], day(DAY1))
        self.assertEqual(got["plan"], 4)
        self.assertEqual(got["p_in"], 10)
        self.assertEqual(got["c_tools"], 1)
        self.assertEqual(got["task"], "mr 7 kid")
        self.assertAlmostEqual(got["usd"], 1.5)


class CostPageTest(unittest.TestCase):
    """The real template, not patched: templates/mr_cost.html."""

    def test_ac4_cost_template_has_the_page_parts(self):
        """p123.pagefill.ac4: AC4: templates/mr_cost.html is the cost page: the gate.js tag, 19 columns, a filter, sort
        headers, a total row, and the range and day lines."""
        text = render("mr_cost", mr_cost([row(1, DAY1, 1.0, 0.5), row(2, DAY2, 2.0, 0.0, child="kid")]))
        self.assertIn('<script src="assets/gate.js">', text)
        self.assertEqual(text.count("<th>"), 19)
        self.assertIn('id="find"', text)
        self.assertIn('data-show="all"', text)
        self.assertIn("thead th", text)  # the sort on a header click
        self.assertIn('id="total"', text)
        self.assertIn("Range: " + day(DAY1), text)
        self.assertIn(f"{day(DAY1)}: $1.5000", text)
        self.assertIn(f"{day(DAY2)}: $2.0000", text)


if __name__ == "__main__":
    unittest.main()
