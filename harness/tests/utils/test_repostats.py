"""Repostats (plan 227, utils/report/repostats.py): the history numbers of a report from a small test history with
merges: PRs, plans, file roles, skips, the top files and the weeks."""
import unittest
from datetime import date

from harness.tests.e2e import git_repo
from harness.utils.git.run import git
from harness.utils.report import repostats


class RepoStatsTest(unittest.TestCase):
    def setUp(self):
        self.repo = git_repo(self, {"README.md": "start\n"})

    def pr(self, number, branch, files, message="", commits=1):
        """One PR: a branch with its commits, merged into work with the PR's merge message."""
        git(self.repo, "checkout", "-q", "-b", branch)
        for n in range(commits):
            for path, body in files.items():
                (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / path).write_text(f"{body} {n}\n", encoding="utf-8")
            git(self.repo, "add", "-A")
            git(self.repo, "commit", "-q", "-m", f"{branch} {n}")
        git(self.repo, "checkout", "-q", "work")
        git(self.repo, "merge", "-q", "--no-ff", branch, "-m", message or f"Merge pull request #{number} from me/{branch}")

    def history(self):
        self.pr(1, "plan/p5-aaa", {"harness/utils/a.py": "A", "harness/tests/utils/test_a.py": "T",
                                   ".claude/docs/handover.md": "H"}, commits=2)
        self.pr(2, "fix-five", {"harness/mcp/actions/x.py": "X"}, "Merge pull request #2 of plan 5")
        self.pr(3, "orch/p6/kid", {"harness/utils/b.py": "B", "orch-probe/hello.py": "P",
                                   ".claude/harness/utils/d.py": "D"})
        self.pr(4, "docs-only", {".claude/docs/map.md": "M"})
        self.pr(5, "plan/p7-ccc", {"harness/utils/c.py": "C"})
        self.pr(0, "side", {"side.txt": "S"}, "Merge branch 'side'")  # no PR: not counted

    def test_s1_report_repo_stats_per_pr_per_plan_roles_top_and_weeks(self):
        """s1.report.repo-stats: files and commits per PR and per plan, file roles, the top files and the weekly median,
        with the plans, PRs and paths it is told to skip left out."""
        self.history()
        found = repostats.analyze(str(self.repo), "work", skip_plans=[7], skip_paths=["orch-probe/"])
        self.assertEqual(found["note"], "")  # a whole history: nothing to deepen
        self.assertEqual((found["prs"]["count"], found["prs"]["skipped"]), (4, 1))
        self.assertEqual(found["prs"]["commits"]["max"], 2)
        f = found["features"]
        self.assertEqual((f["count"], f["code"], f["docs_only"], f["at_most_4"]), (3, 2, 1, 2))
        self.assertEqual((f["files"]["median"], f["files"]["max"], f["prs"]["max"]), (3, 4, 2))  # plan 5: 4, plan 6: 2
        self.assertEqual(f["core"]["max"], 2)  # plan 6: b.py and the old path of d.py
        self.assertEqual(found["roles"]["core"], {"touches": 50, "features": 100})
        self.assertEqual(set(found["roles"]), {"core", "tests", "handover", "wiring"})
        self.assertNotIn("orch-probe/hello.py", [t["file"] for t in found["top"]])
        self.assertIn("harness/utils/d.py", [t["file"] for t in found["top"]])
        self.assertEqual(list(found["weeks"].values()), [3])
        self.assertEqual(list(found["weeks"]), [repostats.week(date.today().isoformat())])
        lines = "\n".join(repostats.text(found))
        self.assertIn("| files / code feature | 3 | 4 | 4 |", lines)
        self.assertIn("| core | 50% | 100% |", lines)
        self.assertEqual(repostats.analyze(str(self.repo), "work", skip_prs=[1, 2])["features"]["code"], 2)  # 6, 7

    def test_s1_report_repo_stats_plan_numbers_paths_and_roles(self):
        """s1.report.repo-stats: a plan number from the branch or the message; old paths as their harness/ ones."""
        for message, plan in (("Merge pull request #9 from me/plan/p226-bc3bfb", 226), ("Merge pull request #2 of plan 5",
                              5), ("Merge pull request #3 from me/orch/p102/kid", 102), ("[p40] x", 40),
                              ("Merge pull request #4 from me/docs", 0), ("Merge pull request #8 from me/x\n\nPlan 31: y", 31),
                              ("Merge orchmove (pull request #341)\n[p154] orchmove: x", 154),
                              ("Merge pull request #186 from gunnybd02/harness/p99-docs", 99)):
            self.assertEqual(repostats.plan_of(message), plan, message)

    def test_s1_report_repo_stats_child_merges_count_as_prs_of_their_plan(self):
        """plan 228: a child's merge (Merge <name> (pull request #N), [pN] in its body) is a PR of plan N, and an older
        branch harness/pN-docs names plan N, so a plan's PRs are grouped."""
        self.pr(1, "plan/p6-aaa", {"harness/utils/a.py": "A"})
        self.pr(2, "orch/p6/kid", {"harness/utils/b.py": "B"}, "Merge kid (pull request #2)\n\n[p6] kid: adds B")
        self.pr(3, "harness/p6-docs", {".claude/docs/map.md": "M"})
        found = repostats.analyze(str(self.repo), "work")
        self.assertEqual((found["prs"]["count"], found["features"]["count"], found["features"]["prs"]["max"]), (3, 1, 3))
        self.assertEqual(found["features"]["files"]["max"], 3)
        self.assertEqual(repostats.path_of(".claude/tests/x.py"), "harness/tests/x.py")
        self.assertEqual([repostats.role(p) for p in (".claude/docs/handover.md", "harness/tests/nets/test_handover.py",
                                                      "harness/gear/detect/a.py", "harness/gear/rules/x.json",
                                                      "harness/mcp/skill_docs/w/SKILL.md", "anchor.py")],
                         ["handover", "handover", "gate", "wiring", "docs", "other"])
        self.assertEqual(repostats.stats([]), {"median": 0, "p90": 0, "max": 0})
        self.assertEqual(repostats.stats(list(range(1, 11)))["p90"], 9)

    def test_s4_report_test_filter_live_test_files_never_count_and_an_empty_pr_is_skipped(self):
        """s4.report.test-filter (plan 229): files under orch-probe/ and .harness/ never count with no skip named; a PR
        left with no file is skipped and named; the caller's skips add to them; text names what was left out."""
        self.pr(1, "plan/p5-aaa", {"harness/utils/a.py": "A", ".harness/notes/kid/start.md": "N"})
        self.pr(2, "orch/p6/kid", {"orch-probe/hello.py": "P", "orch-probe/test_hello_ac.py": "T"})  # a live test only
        self.pr(3, "plan/p7-ccc", {"harness/utils/c.py": "C"})
        found = repostats.analyze(str(self.repo), "work")
        self.assertEqual((found["prs"]["count"], found["prs"]["skipped"], found["features"]["count"]), (2, 1, 2))
        self.assertEqual(found["skipped"], {"plans": [], "prs": [], "empty": [2], "paths": ["orch-probe/", ".harness/"]})
        self.assertNotIn(".harness/notes/kid/start.md", [t["file"] for t in found["top"]])
        self.assertEqual(found["features"]["files"]["max"], 1)
        mine = repostats.analyze(str(self.repo), "work", skip_plans=[7], skip_prs=[1], skip_paths=["x/"])
        self.assertEqual(mine["skipped"], {"plans": [7], "prs": [1], "empty": [2],
                                           "paths": ["orch-probe/", ".harness/", "x/"]})
        self.assertEqual(mine["prs"]["count"], 0)
        self.assertIn("Left out: plans 7; PRs #1; PRs with only test files #2; paths orch-probe/, .harness/, x/.",
                      "\n".join(repostats.text(mine)))


if __name__ == "__main__":
    unittest.main()
