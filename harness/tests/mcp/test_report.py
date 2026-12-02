"""report.mr_cost (mcp/actions/report.py): one call writes the page of a UTC time range and its data, reads GitHub's merged
pull requests first (or the memory joined from Drive copies), and answers the totals and the publish calls."""
import json
import unittest
from pathlib import Path

from harness.assemble.engine.ports import LedgerPort
from harness.mcp.actions import report
from harness.tests import tree
from harness.tests.e2e import copy_tree
from harness.tests.mcp import caller
from harness.tests.utils.test_costrange import D1, D2, DAY, fill
from harness.tests.utils.test_stories import children_fill
from harness.utils.contracts import ActionContext, ActionError
from harness.utils.git.github import GitHubError
from harness.utils.ledger import join
from harness.utils.ledger.store import note


def refused(path, *args):
    raise GitHubError("no github here")


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.port = LedgerPort(self.claude_dir)
        self.port.write(fill)
        self.folder = tree(self, {})
        self.call = caller(self.claude_dir)

    def run_action(self, github=None, **args):
        """The action itself, with a GitHub that answers as the test says."""
        ctx = ActionContext(ports={"ledger": self.port, "github": github or (lambda *a, **k: [])})
        return report.MrCost().run(ctx, {"into": str(self.folder), "repo": "o/r", **args})

    def files(self):
        return self.folder / ".harness-export" / "report"

    def test_p123_ac1_one_call_writes_the_page_and_its_data_and_answers_totals_and_publish_calls(self):
        """p123.reportblock.ac1: AC1: run('report', 'mr_cost', {from, to}) writes the page and its data in one call and
        answers totals and the publish calls."""
        answer = self.call("report", "mr_cost", into=str(self.folder), repo="o/r", **{"from": "2026-01-01", "to": "2026-01-02"})
        self.assertFalse(answer.is_error, answer.text)
        html, data = self.files() / "mr_cost.html", self.files() / "mr_cost.json"
        self.assertTrue(html.is_file() and data.is_file())
        kept = json.loads(data.read_text(encoding="utf-8"))
        self.assertEqual(kept["count"], 2)
        self.assertIn("The Plan", html.read_text(encoding="utf-8"))
        self.assertIn("assets/gate.js", html.read_text(encoding="utf-8"))
        self.assertIn(f"${kept['usd']:.4f}", answer.text)  # the totals
        self.assertIn("2 row(s)", answer.text)
        self.assertIn("mcp__claude-artifacts__publish_files", answer.text)
        self.assertIn("get_artifact", self.run_action(slug="abc-123", **{"from": "2026-01-01"}))

    def test_p123_ac2_from_and_to_are_utc_days_or_iso_times_to_takes_its_whole_day_none_is_all_time(self):
        """p123.reportblock.ac2: AC2: from and to are UTC days or ISO times, to takes its whole day, none means all time, a
        reversed range is refused."""
        self.assertEqual(report.window({"from": "2026-01-01", "to": "2026-01-01"}), (D1, D1 + DAY - 1))
        self.assertEqual(report.window({"from": "2026-01-01T00:00:10Z", "to": "2026-01-01T12:00:00+00:00"}),
                         (D1 + 10000, D1 + 12 * 3600000))
        self.assertEqual(report.window({"from": "2026-01-01T00:00:10"})[0], D1 + 10000)  # no zone: UTC
        start, end = report.window({})
        self.assertEqual(start, 0)
        self.assertGreater(end, D2)  # all time
        with self.assertRaises(ActionError):
            report.window({"from": "2026-01-02", "to": "2026-01-01"})
        with self.assertRaises(ActionError):
            report.window({"from": "not a day"})
        answer = self.call("report", "mr_cost", into=str(self.folder), repo="o/r", **{"from": "2026-01-02", "to": "2026-01-01"})
        self.assertTrue(answer.is_error)
        self.assertIn("reversed", answer.text)
        self.run_action(**{"from": "2026-01-02", "to": "2026-01-02"})  # day 2 alone: both MRs have cost then
        self.assertEqual(json.loads((self.files() / "mr_cost.json").read_text(encoding="utf-8"))["count"], 2)
        self.run_action(**{"from": "2026-01-03"})
        self.assertEqual(json.loads((self.files() / "mr_cost.json").read_text(encoding="utf-8"))["count"], 0)

    def test_p123_ac3_github_merged_pull_requests_come_first_memory_true_reads_the_drive_copies(self):
        """p123.reportblock.ac3: AC3: it reads GitHub's merged pull requests first, as cost_report did, memory true reads
        the copies joined from Drive."""
        calls = []

        def github(method, path, fields=None):
            calls.append(path)
            return [{"number": 77, "title": "from github", "merged_at": "2026-01-01T00:00:09Z", "head": {"ref": "x"}}]

        answer = self.run_action(github=github)
        self.assertEqual(calls, ["repos/o/r/pulls"])
        self.assertIn("#77", answer)
        self.assertTrue(self.port.rows("SELECT 1 FROM pl_notes WHERE kind = 'mr.merged' AND key = '77'"))
        self.assertIn("were not read", self.run_action(github=refused))  # a GitHub that fails is said, the page still comes
        # memory true: no GitHub call, and no memory yet is refused
        calls.clear()
        with self.assertRaises(ActionError):
            self.run_action(github=github, memory=True)
        con = join.opened(join.memory_of(self.port.path))
        try:
            con.row_factory = None
            con.execute("BEGIN")
            fill(con, None, scale=2)
            con.commit()
        finally:
            con.close()
        self.run_action(github=github, memory=True, **{"from": "2026-01-01", "to": "2026-01-01"})
        self.assertEqual(calls, [])
        self.assertAlmostEqual(json.loads((self.files() / "mr_cost.json").read_text(encoding="utf-8"))["parent_usd"], 12.0)

    def test_p123_ac4_cost_report_and_costpage_are_gone_and_the_skills_name_report_mr_cost(self):
        """p123.reportblock.ac4: AC4: ledger.cost_report and costpage.py are gone, the work and orchestrate skills name
        report.mr_cost."""
        from harness.mcp.skills.library import Skills
        from harness.tests import CODE_DIR
        self.assertFalse((CODE_DIR / "harness" / "utils" / "ledger" / "costpage.py").exists())
        self.assertTrue(self.call("ledger", "cost_report", into=str(self.folder)).is_error)
        skills = Skills(CODE_DIR / "harness" / "mcp" / "skill_docs")
        for name in ("work", "orchestrate"):
            text = skills.get(name).text
            self.assertIn("report.mr_cost" if name == "orchestrate" else 'run("report", "mr_cost"', text)
            self.assertNotIn("cost_report", text)

    def test_p123_ac5_the_report_skill_says_the_call_its_inputs_joining_and_the_publish_calls(self):
        """p123.reportblock.ac5: AC5: the report skill says the one call, its inputs, joining Drive copies in a new session,
        and the two publish calls."""
        from harness.mcp.skills.library import Skills
        from harness.tests import CODE_DIR
        text = " ".join(Skills(CODE_DIR / "harness" / "mcp" / "skill_docs").get("report").text.split())
        for part in ('run("report", "mr_cost"', "`from`, `to`", "A reversed range", "all time", "`memory`", "`slug`",
                     "join their copies first", 'run("ledger", "join"', "mcp__claude-artifacts__get_artifact",
                     "mcp__claude-artifacts__publish_files", "**`index.html` only**"):
            self.assertIn(part, text)

    def test_p123_ac6_the_publish_calls_send_index_html_only_so_the_artifact_keeps_its_gate(self):
        """p123.reportblock.ac6: AC6: the answer's publish calls send the page as index.html only, so the artifact keeps
        its own assets/gate.js."""
        for slug in ("", "abc-123"):
            answer = self.run_action(slug=slug)
            files = answer.split('"files": ')[1] if slug else answer.split('"files": ')[1]
            sent = json.loads(files.split("]")[0] + "]")
            self.assertEqual([f["as"] for f in sent], ["index.html"])
            self.assertEqual(Path(sent[0]["path"]).name, "mr_cost.html")  # the template's page, sent as index.html
            self.assertNotIn('"as": "assets/gate.js"', answer)
        self.assertFalse((self.files() / "assets").exists())
        self.assertIn("no password gate until its own assets/gate.js", self.run_action())
        self.assertIn('"slug": "abc-123"', self.run_action(slug="abc-123"))
        self.assertIn("base_version", self.run_action(slug="abc-123"))

    def test_p138_childpage_ac1_report_children_for_a_plan_writes_the_page_and_its_data_into_the_folder(self):
        """p138.childpage.ac1: AC1: report children for plan 136 writes children.html and children.json in
        .harness-export/report/ of the working folder."""
        self.port.write(children_fill)
        answer = self.call("report", "children", into=str(self.folder), plan=136)
        self.assertFalse(answer.is_error, answer.text)
        html, data = self.files() / "children.html", self.files() / "children.json"
        self.assertTrue(html.is_file() and data.is_file())
        kept = json.loads(data.read_text(encoding="utf-8"))
        self.assertEqual([c["name"] for c in kept["children"]], ["alpha", "beta"])
        self.assertIn("Children of plan 136", html.read_text(encoding="utf-8"))

    def test_p138_childpage_ac5_a_plan_with_no_children_is_refused_naming_its_number(self):
        """p138.childpage.ac5: AC5: a plan with no children is refused, naming its number; the action has its rule
        action.report.children."""
        self.port.write(children_fill)
        answer = self.call("report", "children", into=str(self.folder), plan=999)
        self.assertTrue(answer.is_error)
        self.assertIn("plan 999 has no children", answer.text)
        self.assertFalse((self.files() / "children.html").exists())
        from harness.tests import CODE_DIR
        rules = json.loads((CODE_DIR / "harness" / "gear" / "rules" / "actions.json").read_text(encoding="utf-8"))["rules"]
        self.assertIn("action.report.children", [r["code"] for r in rules])

    def test_p138_childpage_ac6_the_answer_gives_the_totals_and_the_publish_calls_as_mr_cost_does(self):
        """p138.childpage.ac6: AC6: the answer gives totals (children, USD, working minutes) and the publish calls as mr_cost
        does."""
        self.port.write(children_fill)
        answer = self.call("report", "children", into=str(self.folder), plan=136)
        self.assertIn("2 child(ren)", answer.text)
        self.assertIn("$2.5000", answer.text)
        self.assertIn("20.0 working minute(s)", answer.text)
        self.assertIn("mcp__claude-artifacts__publish_files", answer.text)
        self.assertIn('"as": "index.html"', answer.text)
        self.assertNotIn('"as": "children.json"', answer.text)
        updated = self.call("report", "children", into=str(self.folder), plan=136, slug="abc-123")
        self.assertIn("get_artifact", updated.text)
        self.assertIn('"slug": "abc-123"', updated.text)
        self.assertIn("base_version", updated.text)

    def test_the_action_refuses_a_folder_that_is_not_one(self):
        self.assertTrue(self.call("report", "mr_cost", into=str(self.folder / "nope")).is_error)

    def test_s2_report_analyze_one_call_gives_the_history_and_the_tool_calls(self):
        """s2.report.analyze-one-call (plan 227): one report.analyze call answers the history and the tool parts together,
        writes them as one JSON, and refuses a repo that is no clone."""
        from harness.tests.e2e import git_repo
        from harness.utils.git.run import git
        repo = git_repo(self, {"README.md": "start\n"})
        git(repo, "checkout", "-q", "-b", "plan/p5-aaa")
        (repo / "harness" / "utils").mkdir(parents=True)
        (repo / "harness" / "utils" / "a.py").write_text("A = 1\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "Add A")
        git(repo, "checkout", "-q", "work")
        git(repo, "merge", "-q", "--no-ff", "plan/p5-aaa", "-m", "Merge pull request #1 of plan 5")
        self.port.write(lambda con, rec: con.execute("INSERT INTO act_tool_calls (sid, agent, tool, service, at, plan_id, "
                                                     "uid) VALUES ('s1', '', 'Bash', '', 1764633600000, NULL, 'u1')"))
        answer = self.call("report", "analyze", repo=str(repo), branch="work", into=str(self.folder), skipPaths=["x/"])
        self.assertFalse(answer.is_error, answer.text)
        for part in ("## Core results (work of", "- PRs merged: 1 (0 left out", "- Features (plans): 1 (1 with code",
                     "- Tool calls: ", "Left out: paths orch-probe/, .harness/, x/."):  # plan 229: the core results
            self.assertIn(part, answer.text)
        kept = json.loads((self.files() / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["parts"]["history"]["prs"]["count"], 1)
        self.assertGreaterEqual(kept["parts"]["tools"]["tools"].get("Bash", 0), 1)  # the fill's rows and the one above
        self.assertTrue(self.call("report", "analyze", repo=str(self.folder), into=str(self.folder)).is_error)

    def test_s6_report_load_action_names_the_listing_then_refuses_with_no_store(self):
        """s6.report.load-action (plan 229): run report load answers the load's next calls (here the listing search);
        with no store folder set it is refused, saying there is no store."""
        import os
        from unittest import mock
        from harness.utils.ledger import store, storeplans
        with mock.patch.dict(os.environ, {store.ENV: "fakestoreroot000000001"}):
            answer = self.call("report", "load")
            self.assertFalse(answer.is_error, answer.text)
            self.assertIn("Step 1, list the store", answer.text)
            self.assertIn(storeplans.load_call(), answer.text)
        with mock.patch.dict(os.environ, {store.ENV: ""}):
            refused = self.call("report", "load")
        self.assertTrue(refused.is_error)
        self.assertIn("no store to load from", refused.text)

    def test_s6_report_analyze_page_writes_the_page_and_answers_core_results_and_publish_calls(self):
        """s6.report.analyze-page (plan 229): analyze writes project.html (the template, its gate) and project.json, and
        answers the seven core results, the store line and the publish calls; a slug makes them an update."""
        from harness.tests.e2e import git_repo
        repo = git_repo(self, {"README.md": "start\n"})
        answer = self.call("report", "analyze", repo=str(repo), branch="work", into=str(self.folder))
        self.assertFalse(answer.is_error, answer.text)
        html = (self.files() / "project.html").read_text(encoding="utf-8")
        for part in ("<title>Project report</title>", "assets/gate.js", "<h2>Drive store</h2>"):
            self.assertIn(part, html)
        lines = answer.text.splitlines()
        self.assertEqual(sum(1 for x in lines if x.startswith("- ")), 7)
        for part in ("- Store: 0 copies", "Store: 0 ledger copies", "Page written to", "project.json",
                     "mcp__claude-artifacts__publish_files", "tell the user the core results in their language"):
            self.assertIn(part, answer.text)
        updated = self.call("report", "analyze", repo=str(repo), branch="work", into=str(self.folder), slug="abc-123")
        self.assertIn("get_artifact", updated.text)
        self.assertIn('"slug": "abc-123"', updated.text)


if __name__ == "__main__":
    unittest.main()
