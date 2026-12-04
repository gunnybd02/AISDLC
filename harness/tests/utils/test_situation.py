"""now (harness/utils/context/situation.py): the repository, its map, the session's plan and open step, the last
verify, and the next calls, in a few lines; with no plan or no map it names the first call."""
import subprocess
import unittest
from unittest import mock

from harness.tests import tree
from harness.utils.context import checkpoints, situation

RMAP = {"name": "shop", "file": "/ctx/shop/semantic.yaml", "map": {"modules": {"plan": {}, "verify": {}}}}
BASE = {"url": "https://github.com/acme/shop", "clone": "/work/shop", "branch": "plan/p7-abc", "head": "0123456789ab"}


def plan(**over):
    """The plan facts of an open step, changed by over."""
    return {"number": 7, "title": "Greet people", "phase": "execute", "step": 1, "steps": 3, "commit": "Add greet",
            "files": ["src/greet.py", "tests/test_greet.py"], "owed": [("s2.greet.hello", True)], "verified": True,
            "changed": [], **over}


class Port:
    """The ledger port's one read now makes: the newest receipt."""

    def __init__(self, receipt):
        self.found = receipt

    def receipt(self, plan):
        return self.found


class SituationTest(unittest.TestCase):
    def test_s3_context_now_says_where_the_agent_stands_and_the_next_calls(self):
        """s3.context.now: the repository line, the map line, the plan and open step with the files it may change,
        the behaviours it owes and the last verify; Next follows the state (tests, verify, step_done, merge), and a
        missing plan or map names the first call."""
        lines = situation.lines({**BASE, "map": RMAP, "problem": "", "plan": plan()})
        self.assertEqual(lines, [
            "shop: https://github.com/acme/shop, branch plan/p7-abc at 0123456789ab (/work/shop)",
            "Map: /ctx/shop/semantic.yaml, 2 modules: plan, verify",
            "Plan 7: Greet people; step 2 of 3: Add greet",
            "May change: src/greet.py, tests/test_greet.py",
            "Owes: s2.greet.hello (test written)",
            "Last verify: green",
            'Next: run("plan", "step_done", {"message": "<what the step did>"})'])

        red = situation.lines({**BASE, "map": RMAP, "problem": "",
                               "plan": plan(owed=[("s2.greet.hello", False)], verified=False, changed=["src/a.py"])})
        self.assertIn("Owes: s2.greet.hello (test missing)", red)
        self.assertIn("Last verify: RED; changed since a green one: src/a.py", red)
        self.assertTrue(red[-1].startswith('Next: write the test of s2.greet.hello; then run("verify", "run", {})'))

        done = situation.lines({**BASE, "map": RMAP, "problem": "", "plan": plan(phase="deliver")})
        self.assertIn("Plan 7: Greet people; all 3 steps done, in Deliver.", done)
        self.assertIn('run("plan", "merge", {"pr": <its number>})', done[-1])

        bare = situation.lines({**BASE, "map": None, "problem": "no context folder: give path", "plan": None})
        self.assertEqual(bare[1:3], ["Map: none (no context folder: give path)",
                                     "Plan: none in force in this session."])
        self.assertTrue(bare[-1].startswith('Next: present a plan: run("plan", "plan_present"'))
        self.assertIn('run("context", "map"', bare[-1])

    def test_s3_context_now_reads_the_open_step_of_the_ticket(self):
        """s3.context.now: the facts of an open ticket: its number, open step, files, owed behaviours with whether
        each test exists, and the last verify; a closed ticket or none gives no plan."""
        root = tree(self, {"tests/test_greet.py": "x = 1\n"})
        steps = [{"commit": "Start", "files": ["a.py"]},
                 {"commit": "Add greet", "files": ["src/greet.py"], "tests": ["tests/test_greet.py"]}]
        behaviors = [{"id": "s1.start", "step": 1, "test": "tests/test_start.py"},
                     {"id": "s2.greet.hello", "step": 2, "test": "tests/test_greet.py"},
                     {"id": "s2.greet.bye", "step": 2, "test": "tests/test_bye.py"}]
        ticket = {"state": "open", "phase": "execute", "step": 1, "rootId": 7,
                  "plan": {"root": str(root), "title": "Greet people", "steps": steps, "behaviors": behaviors}}
        with mock.patch.object(situation, "unverified", return_value=["src/greet.py"]):
            found = situation.plan_facts(Port({"ok": 0, "files": {}}), ticket)
            closed = situation.facts(Port(None), {**ticket, "state": "closed"}, "", "", None, "x")
        self.assertEqual(found, {"number": 7, "title": "Greet people", "phase": "execute", "step": 1, "steps": 2,
                                 "commit": "Add greet", "files": ["src/greet.py", "tests/test_greet.py"],
                                 "owed": [("s2.greet.hello", True), ("s2.greet.bye", False)], "verified": False,
                                 "changed": ["src/greet.py"]})
        self.assertIsNone(closed["plan"])


class CheckpointTest(unittest.TestCase):
    def test_p246_stepsync_ac4_now_names_the_last_checkpoint_and_how_far_the_branch_is_ahead(self):
        """AC4: now names the last checkpoint's commit and how many commits the branch is ahead of it."""
        url = "https://github.com/acme/shop"
        clone = tree(self, {"a.py": "X = 1\n"})
        context = tree(self, {})

        def run_git(*words):
            return subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@t", *words],
                                  check=True, capture_output=True, text=True).stdout.strip()
        run_git("init", "-q", "-b", "main")
        run_git("add", "-A")
        run_git("commit", "-q", "-m", "one")
        first = run_git("rev-parse", "HEAD")
        rmap = {**RMAP, "folder": str(context)}
        self.assertIsNone(situation.checkpoint(rmap, url, str(clone), "main"))  # no sync yet
        checkpoints.add(context / checkpoints.FILE, "acme/shop", "main", first, "sha", "me")
        (clone / "a.py").write_text("X = 2\n")
        run_git("commit", "-q", "-a", "-m", "two")
        mark = situation.checkpoint(rmap, url, str(clone), "main")
        self.assertEqual(mark, {"commit": first[:12], "ahead": 1})
        lines = situation.lines({**BASE, "map": rmap, "problem": "", "plan": None, "checkpoint": mark})
        self.assertIn(f"Checkpoint: {first[:12]}, the branch is 1 commit(s) ahead of it", lines)
        self.assertIsNone(situation.checkpoint(None, url, str(clone), "main"))


class PullTest(unittest.TestCase):
    URL = "https://github.com/acme/shop"

    def answer(self, prs, runs):
        def call(method, path, fields=None):
            return prs if "/pulls?" in path else {"check_runs": runs}
        return mock.patch.object(situation, "call", side_effect=call)

    def test_p256_nowpr_ac1_now_names_the_open_pull_request_or_says_none(self):
        """AC1: now names the branch's open pull request (number, draft or ready) or says it has none."""
        with self.answer([{"number": 12, "draft": True}], []) as called:
            found = situation.pull(self.URL, "orch/x", "abc")
        self.assertEqual(found["pr"], {"number": 12, "draft": True})
        self.assertIn("head=acme:orch/x", called.call_args_list[0].args[1])
        self.assertEqual(situation.pull_lines(found, "orch/x")[0], "Pull request: #12, draft")
        with self.answer([{"number": 13, "draft": False}], []):
            ready = situation.pull(self.URL, "b", "abc")
        self.assertEqual(situation.pull_lines(ready, "b")[0], "Pull request: #13, ready")
        with self.answer([], []):
            none = situation.pull(self.URL, "b", "abc")
        self.assertEqual(situation.pull_lines(none, "b")[0], "Pull request: none open for branch b")

    def test_p256_nowpr_ac2_now_names_the_ci_of_the_head(self):
        """AC2: now names the head's CI: green, red with the failed checks, running, or none."""
        ok = {"name": "unit", "status": "completed", "conclusion": "success"}
        bad = {"name": "lint", "status": "completed", "conclusion": "failure"}
        busy = {"name": "e2e", "status": "in_progress", "conclusion": None}
        for runs, line in (([ok], "CI at head: green"), ([ok, bad, busy], "CI at head: red (lint)"),
                           ([ok, busy], "CI at head: running"), ([], "CI at head: none")):
            with self.answer([], runs):
                found = situation.pull(self.URL, "b", "abc")
            self.assertEqual(situation.pull_lines(found, "b")[1], line)

    def test_p256_nowpr_ac3_no_github_is_one_line(self):
        """AC3: with no GitHub access or a repository not on GitHub, now says so in one line and answers the rest."""
        with mock.patch.object(situation, "call", side_effect=situation.GitHubError("x")):
            down = situation.pull(self.URL, "b", "abc")
        self.assertEqual(situation.pull_lines(down, "b"), ["GitHub not asked: no GitHub access from here"])
        off = situation.pull("git@example.org:a/b.git", "b", "abc")
        self.assertEqual(situation.pull_lines(off, "b"), ["GitHub not asked: the repository is not on GitHub"])
        lines = situation.lines({**BASE, "map": None, "problem": "p", "plan": None, "pull": down})
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[2], "GitHub not asked: no GitHub access from here")


if __name__ == "__main__":
    unittest.main()
