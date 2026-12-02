"""Project (plan 229, utils/report/project.py): the core results of a report and the data templates/project.html fills
from, with no key missing, for a full report and an empty one."""
import unittest

from harness.utils.report import page, project

S = {"median": 3, "p90": 4.5, "max": 9}
HISTORY = {"note": "", "prs": {"count": 120, "skipped": 6, "files": S, "commits": S},
           "features": {"count": 80, "code": 70, "docs_only": 10, "files": S, "core": {"median": 1, "p90": 2, "max": 5},
                        "prs": S, "commits": S, "at_most_4": 41},
           "roles": {"core": {"touches": 30, "features": 90}, "tests": {"touches": 25, "features": 95}},
           "top": [{"file": "harness/mcp/actions/plan.py", "features": 21, "share": 30}],
           "weeks": {"2026-W47": 6, "2026-W48": 3.5},
           "skipped": {"plans": [101], "prs": [], "empty": [55], "paths": ["orch-probe/", ".harness/"]}}
TOOLS = {"calls": 5000, "refused": 40, "asked": 12, "all_sessions": 9,
         "sessions": [{"sid": "s1", "title": "Report", "calls": 300, "refused": 2, "asked": 1, "first": "2026-12-01",
                       "last": "2026-12-02", "tools": ["Bash", "Edit"]}],
         "tools": {"Bash": 3000, "Edit": 2000}, "days": {"2026-12-01": 1000, "2026-12-02": 4000}}
STORE = {"copies": 471, "kinds": {"session": 400, "plan": 50, "parent": 6, "child": 15}, "loaded": 120, "own": 340,
         "missing": 11, "folders": 222, "listed": 471, "bytes": 95_000_000, "first": "2026-11-17", "last": "2026-12-02",
         "days": {"2026-12-02": 3}}
EMPTY_S = {"median": 0, "p90": 0, "max": 0}
EMPTY = ({"note": "", "prs": {"count": 0, "skipped": 0, "files": EMPTY_S, "commits": EMPTY_S},
          "features": {"count": 0, "code": 0, "docs_only": 0, "files": EMPTY_S, "core": EMPTY_S, "prs": EMPTY_S,
                       "commits": EMPTY_S, "at_most_4": 0}, "roles": {}, "top": [], "weeks": {},
          "skipped": {"plans": [], "prs": [], "empty": [], "paths": ["orch-probe/", ".harness/"]}},
         {"calls": 0, "refused": 0, "asked": 0, "all_sessions": 0, "sessions": [], "tools": {}, "days": {}},
         {"copies": 0, "kinds": {"session": 0, "plan": 0, "parent": 0, "child": 0}, "loaded": 0, "own": 0, "missing": 0,
          "folders": 0, "listed": 0, "bytes": 0, "first": "", "last": "", "days": {}})


class ProjectTest(unittest.TestCase):
    def test_s5_report_core_results_seven_labels_and_values_in_one_order(self):
        """s5.report.core-results: the same seven core results every time, each a label, a value and a note."""
        tiles = project.core(HISTORY, TOOLS, STORE)
        self.assertEqual([t["label"] for t in tiles], [
            "PRs merged", "Features (plans)", "Files per code feature", "Core files per code feature",
            "Most touched file", "Tool calls", "Store"])
        self.assertEqual([t["value"] for t in tiles], ["120", "80", "3", "1", "harness/mcp/actions/plan.py", "5000",
                                                       "471 copies"])
        self.assertEqual(tiles[2]["note"], "median; p90 4.5, max 9")
        self.assertEqual(tiles[6]["note"], "120 in the memory, 340 this session's own, 11 missing")
        self.assertEqual(project.core(*EMPTY)[4]["value"], "none")

    def test_s5_report_project_template_fills_with_no_missing_key_and_shows_each_section(self):
        """s5.report.project-template: the page fills from collect with no missing key, shows each section and the
        core results, loads the artifact's gate, and an empty report fills too."""
        data = project.collect("/r", "main", "2026-12-02 05:00", HISTORY, TOOLS, STORE)
        html = page.fill(page.TEMPLATES.joinpath("project.html").read_text(encoding="utf-8"), data)
        for part in ("<title>Project report</title>", '<script src="assets/gate.js"></script>', "<h2>History</h2>",
                     "<h2>Most touched files</h2>", "<h2>Tool calls</h2>", "<h2>Drive store</h2>",
                     '<div class="value">harness/mcp/actions/plan.py</div>', "<td>files / code feature</td>",
                     "<code>harness/mcp/actions/plan.py</code>", '<span>Bash</span><div class="track"><div class="fill" '
                     'style="width:100%">', "<td>Report</td>", "2026-12-01 to 2026-12-02",
                     "Left out: plans 101; PRs with only test files #55; paths orch-probe/, .harness/.",
                     "Store: 471 ledger copies (400 session, 50 plan, 6 parent, 15 child) in 222 folders, 95.0 MB"):
            self.assertIn(part, html)
        self.assertNotIn("{{", html)
        self.assertEqual(data["weeks"][1], {"week": "2026-W48", "median": "3.5", "bar": 58})
        self.assertEqual(data["parts"]["store"]["copies"], 471)
        empty = page.render("project", project.collect("/r", "main", "now", *EMPTY))
        self.assertIn("<h2>Drive store</h2>", empty)
        self.assertNotIn("{{", empty)

    def test_s3_report_role_bars_each_bar_of_a_role_row_in_its_own_track(self):
        """s3.report.role-bars (plan 230): the second bar of a role row spilled below its row on the live page; each
        bar now sits in its own track, the two stacked in one row."""
        html = page.render("project", project.collect("/r", "main", "now", HISTORY, TOOLS, STORE))
        self.assertIn('<span>core</span><div class="bars"><div class="track"><div class="fill" style="width:30%"></div>'
                      '</div><div class="track"><div class="fill two" style="width:90%"></div></div></div>', html)
        self.assertNotIn('style="width:30%"></div><div class="fill two"', html)


if __name__ == "__main__":
    unittest.main()
