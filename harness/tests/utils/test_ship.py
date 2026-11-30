"""h20.ship: git.commit commits named plan files (verified, guarded) and step_done adopts the commit; git.push pushes a
unit plan's branch in deliver only (never the home, never a protected branch); mr_open opens the merge request only
after the user's Yes on its full text. Push and merge request are kept in pl_git_audit."""
import json
import re
import unittest
from unittest import mock

from harness.assemble.engine.build import items_of
from harness.assemble.engine.ports import LedgerPort
from harness.assemble.engine.runner import Act
from harness.assemble.engine.wire_mcp import ports_of
from harness.utils.contracts import YES, Event, Verdict
from harness.utils.git.github import GitHubError
from harness.utils.git.run import git
from harness.utils.plan import desk, ship, tickets
from harness.utils.plan.approval import approvals
from harness.utils.plan.ship import ShipError, git_commit, git_push, mr_open
from harness.utils.plan.steps import step_done
from harness.utils.plan.verify import verify
from harness.tests import tree
from harness.tests.e2e import copy_tree, git_repo

TEST = "import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n"


class ShipTest(unittest.TestCase):
    def setUp(self):
        self.claude_dir = copy_tree(self)
        self.repo = git_repo(self, {"a.py": "X = 1\n", "test_a.py": TEST, "b.md": "b\n"})
        self.remote = tree(self, {})
        git(self.remote, "init", "-q", "--bare")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        self.port = LedgerPort(self.claude_dir)
        ports = ports_of(items_of(self.claude_dir), self.claude_dir)
        self.commit_judge, self.git_judge = ports["commit_judge"], ports["git_judge"]
        items = {**desk.normalize(desk.clean({"title": "Set the value", "what": ["w"], "files": ["a.py", "b.md"],
                                              "tests": ["test_a.py"], "banned": ["wip"]})), "root": str(self.repo),
                 "verify": ["{python}", "-m", "unittest", "discover", "-s", "."]}  # set by the server from its repo
        plan_id, _, q = self.port.present(items, sid="s1")
        approvals(self.port, "s1", {q: YES})
        self.port.touch_session("s1")  # the session the server works for: its plan's banned words hold
        self.plan_id = plan_id

    def commit(self, files, message="Set X"):
        return git_commit(self.port, "s1", files, message, self.commit_judge)

    def refused(self, why, call):
        with self.assertRaises(ShipError) as caught:
            call()
        self.assertIn(why, str(caught.exception))

    def test_git_commit_commits_named_verified_files_and_step_done_adopts_it(self):
        (self.repo / "a.py").write_text("X = 2\n", encoding="utf-8")
        self.refused("git-commit-unverified: a.py", lambda: self.commit(["a.py"]))
        verify(self.port, [], self.plan_id)
        for files, why in ((["."], "never ."), (["../x.py"], "outside"), (["other.py"], "git-commit-outside-plan"),
                           ([], "a list of paths")):
            with self.subTest(why=why):
                self.refused(why, lambda: self.commit(files))
        self.refused("no AI mark", lambda: self.commit(["a.py"], "Set X\n\nCo-Authored-By: Claude <x@anthropic.com>"))
        self.refused("bans", lambda: self.commit(["a.py"], "WIP set x"))
        self.assertIn("call step_done", self.commit(["a.py"]))
        self.assertEqual(self.port.ticket("s1")["noted"], [git(self.repo, "rev-parse", "HEAD").strip()])
        self.assertIn("Adopted", step_done(self.port, "s1", "Set X"))
        self.assertEqual((self.port.ticket("s1")["state"], self.port.ticket("s1")["phase"]), ("open", "deliver"))

    def test_no_commit_without_a_plan_or_on_a_protected_branch(self):
        self.refused("git-commit-no-plan", lambda: git_commit(self.port, "s9", ["a.py"], "m", self.commit_judge))
        git(self.repo, "checkout", "-q", "-b", "main")
        self.refused("git-commit-protected-branch", lambda: self.commit(["a.py"]))

    def deliver(self):
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "phase": "deliver"}))

    def test_git_push_pushes_a_unit_plan_in_deliver_only(self):
        self.refused("git-push-wrong-phase", lambda: git_push(self.port, "s1", self.git_judge))
        self.deliver()
        with mock.patch.object(self.port, "is_home", return_value=True):
            self.refused("git-home-never-pushes", lambda: git_push(self.port, "s1", self.git_judge))
        self.assertIn("Pushed work", git_push(self.port, "s1", self.git_judge))
        self.assertEqual(git(self.remote, "rev-parse", "work").strip(), git(self.repo, "rev-parse", "HEAD").strip())
        (row,) = self.port.rows("SELECT kind, local_ref FROM pl_git_audit")
        self.assertEqual((row["kind"], row["local_ref"]), ("push", "work"))
        git(self.repo, "checkout", "-q", "-b", "main")
        self.refused("git-push-protected-branch", lambda: git_push(self.port, "s1", self.git_judge))

    def test_a_merge_request_opens_only_after_the_yes_on_its_full_text(self):
        self.deliver()
        self.refused("push work first", lambda: mr_open(self.port, "s1", "Set X", "Sets X to 2", "main"))
        git_push(self.port, "s1", self.git_judge)
        self.refused("AI tool's name", lambda: mr_open(self.port, "s1", "Set X", "Made with Claude Code", "main"))
        self.refused("banned word wip", lambda: mr_open(self.port, "s1", "WIP set X", "x", "main", ("wip",)))
        asked = mr_open(self.port, "s1", "Set X", "Sets X to 2", "main")
        q = re.search(r"exactly:\n(.+?)\nOptions", asked, re.S).group(1)
        self.assertTrue(q.startswith("Open MR work → main: \"Set X\" [m"))
        event = Event("PostToolUse", "AskUserQuestion", {"questions": [{"question": q}]}, "s1", str(self.repo))
        self.assertIn("confirms", " ".join(Act(self.port).run(event, {"answers": {q: "Allow"}}, Verdict("allow"))))
        self.assertIn("exactly", mr_open(self.port, "s1", "Set X", "Other text", "main"))  # another text: asked again
        with mock.patch.object(ship, "open_mr", return_value={"iid": 7, "web_url": "https://gl/x/-/merge_requests/7"}) as made, \
                mock.patch.object(ship, "project_of", return_value=("https://gl/api/v4", "group/x")):
            self.assertEqual(mr_open(self.port, "s1", "Set X", "Sets X to 2", "main"),
                             "Merge request !7 opened: https://gl/x/-/merge_requests/7")
        self.assertEqual(made.call_args.args[2:5], ("work", "main", "Set X"))
        self.assertEqual([r["kind"] for r in self.port.rows("SELECT kind FROM pl_git_audit ORDER BY at, rowid")],
                         ["push", "mr"])


class MergeTest(unittest.TestCase):
    """p102.planmerge: plan.merge merges the plan's own pull request on green CI and only then closes the plan."""

    def setUp(self):
        ShipTest.setUp(self)  # the same plan, repository and ledger
        self.into = tree(self, {})
        (self.repo / "a.py").write_text("X = 2\n", encoding="utf-8")
        verify(self.port, [], self.plan_id)
        step_done(self.port, "s1", "Set X")
        self.sha = git(self.repo, "rev-parse", "HEAD").strip()
        self.pr = {"state": "open", "merged": False, "draft": False, "head": {"sha": self.sha}, "base": {"ref": "main"},
                   "title": "Set the value"}
        self.workflow = False
        self.runs, self.calls = [{"name": "tests", "status": "completed", "conclusion": "success"}], []
        patch = mock.patch.object(ship.home, "origin_of", return_value="https://github.com/o/r")
        patch.start()
        self.addCleanup(patch.stop)
        pausing = mock.patch.object(ship, "pause")  # the waits of a re-read are recorded, never really slept
        self.pause = pausing.start()
        self.addCleanup(pausing.stop)

    def github(self, method, path, fields=None):
        self.calls.append((method, path))
        if path.endswith("/merge"):
            return {"sha": "m" * 40}
        if "/contents/" in path:  # a workflow file at the commit: CI is expected, or GitHub's 404 (no CI at all)
            if not self.workflow:
                raise GitHubError("gh api: Not Found (HTTP 404)")
            return [{"name": "ci.yml"}]
        if "/check-runs" in path:
            return {"check_runs": self.runs}
        if path.endswith("/status"):
            return {"statuses": []}
        return self.pr

    def merge(self, folder="", sid="s1"):
        return ship.plan_merge(self.port, sid, 7, self.github, folder, str(self.into))

    def merged(self):
        return any(c[0] == "PUT" for c in self.calls)

    def notes(self):
        return [json.loads(r["text"]) for r in self.port.rows(
            "SELECT text FROM pl_notes WHERE kind = 'mr.merged' ORDER BY at, rowid")]

    def refused(self, why):
        with self.assertRaises(ShipError) as caught:
            self.merge()
        self.assertIn(why, str(caught.exception))
        self.assertFalse(self.merged())  # nothing is merged
        self.assertEqual(self.notes(), [])  # and no mr.merged note is kept (AC3)
        self.assertEqual(self.port.ticket("s1")["state"], "open")  # and the plan stays open

    def test_s1_ship_number_a_revised_plans_merge_keeps_and_names_the_plans_number(self):
        """s1.ship.number: plan.merge of a revised plan keeps its MR under the plan's number (its first approval's) and
        names that number in the merge commit's title and its delivered line (plan 128: #285 was kept as 127, rev 2's
        id of plan 126, and the cost page had no row for it)."""
        self.assertNotEqual(self.port.ticket("s1")["plan"]["id"], 50)
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "rootId": 50}))  # a revision's id is not 50
        titles = []

        def github(method, path, fields=None):
            if method == "PUT":
                titles.append((fields or {}).get("commit_title"))
            return self.github(method, path, fields)
        text = ship.plan_merge(self.port, "s1", 7, github, "", str(self.into))
        self.assertEqual([n["plan"] for n in self.notes()], [50])
        self.assertEqual(titles, ["Merge pull request #7 of plan 50"])
        self.assertIn("Plan 50 (", text)

    def test_s3_merge_children_first_a_parents_own_pull_request_merges_after_every_child(self):
        """s3.merge.children-first (plan 191): plan 190 merged its control pull request while newsession still worked,
        which ended the watch its handback review needed. plan.merge of a parent is refused while a child is neither
        merged nor forgotten, nothing merged; once every child is, it merges and the plan stays open for the close."""
        def crew(team):
            def save(con, rec):
                found = tickets.latest(con, "s1")
                tickets.save(con, {**found, "plan": {**found["plan"], "children": [{"name": "bow"}, {"name": "late"}]},
                                   "crew": team})
            self.port.write(save)
        merged = {"state": "accepted", "merged": {"sha": "b" * 40}}
        crew({"bow": merged, "late": {"state": "running"}})
        self.refused("merge-children-running: late")
        crew({"bow": merged, "late": {"state": "forgotten"}})
        self.assertIn("The plan stays open", self.merge())
        self.assertTrue(self.merged())

    def test_ac1_a_merged_plan_pull_request_keeps_an_mr_merged_note(self):
        """AC1: plan.merge keeps a mr.merged note: number, title, merge time, repo and the plan's desk id."""
        desk = self.port.ticket("s1")["draft"]
        self.merge()
        (note,) = self.notes()
        self.assertEqual((note["number"], note["title"], note["repo"]), (7, "Set the value", "o/r"))
        self.assertEqual((note["desk"], note["child"]), (desk, ""))
        self.assertIsInstance(note["mergedAt"], int)
        self.assertEqual(self.port.rows("SELECT key FROM pl_notes WHERE kind = 'mr.merged'")[0]["key"], "7")

    def test_ac3_a_merge_github_refuses_keeps_no_note(self):
        """AC3: a merge GitHub refuses is refused with nothing merged and no mr.merged note kept."""
        def refusing(method, path, fields=None):
            if method == "PUT":
                raise GitHubError("gh api PUT: Method Not Allowed (HTTP 405)")
            return self.github(method, path, fields)
        with self.assertRaises(ShipError) as caught:
            ship.plan_merge(self.port, "s1", 7, refusing, "", str(self.into))
        self.assertIn("merge-github", str(caught.exception))
        self.assertEqual(self.notes(), [])
        self.assertEqual(self.port.ticket("s1")["state"], "open")

    def test_ac2_green_ci_merges_at_the_last_commit_and_closes_the_plan(self):
        """AC2: head = the plan's last commit, base = the plan's base, CI green: merged at that sha, closed delivered."""
        text = self.merge()
        self.assertIn(("PUT", "repos/o/r/pulls/7/merge"), self.calls)
        ticket = self.port.ticket("s1")
        self.assertEqual((ticket["state"], ticket["closeReason"]), ("closed", "delivered"))
        self.assertIn(self.sha[:12], text)
        self.assertEqual([r["event"] for r in self.port.rows("SELECT event FROM pl_plan_events WHERE plan_id = ? ORDER BY n",
                                                              (self.plan_id,))][-1], "delivered")
        self.assertEqual([r["kind"] for r in self.port.rows("SELECT kind FROM pl_git_audit")], ["merge"])

    def test_ac3_the_answer_names_the_merge_commit_and_gives_the_plan_close_copy(self):
        """AC3: the merge commit, and the plan-close ledger copy as orchestra close gives it."""
        text = self.merge(folder="STORE")
        self.assertIn("merge commit " + "m" * 12, text)
        self.assertIn("is delivered", text)
        self.assertIn("plan-close", text)
        self.assertEqual(len(list(self.into.glob("**/*plan-close*.db.xz"))), 1)

    def test_ac4_red_or_not_green_ci_is_refused_naming_the_failed_checks(self):
        """AC4 (s1.merge.ci-gate): red names the failed checks; running, and a workflow with no run yet, wait;
        nothing is merged and the plan stays open."""
        self.runs = [{"name": "tests", "status": "completed", "conclusion": "failure", "html_url": "https://x/1"}]
        self.refused("merge-ci-red: CI of #7 is red (tests (https://x/1))")
        self.runs = [{"name": "tests", "status": "in_progress"}]
        self.refused("merge-ci-wait: CI of #7 is running")
        self.runs, self.workflow = [], True  # a workflow file at the head, but no run of it yet
        self.refused("merge-ci-wait: CI of #7 is waiting")

    def test_s1_no_ci_merges_a_plan_without_children_and_closes_it_delivered(self):
        """s1.merge.no-ci (plan 106): no workflow file and no run at the head: CI is in the session now, so the plan's
        own pull request merges at its last commit, the answer says no CI ran and the steps' verify was the check, and
        the plan closes delivered."""
        self.runs, self.workflow = [], False
        text = self.merge()
        self.assertIn(("PUT", "repos/o/r/pulls/7/merge"), self.calls)
        self.assertIn("no CI ran on it: each step's green verify was the check", text)
        self.assertIn(self.sha[:12], text)
        ticket = self.port.ticket("s1")
        self.assertEqual((ticket["state"], ticket["closeReason"]), ("closed", "delivered"))

    def test_ac5_a_pull_request_that_is_not_the_plans_is_refused(self):
        """AC5: no plan, not in Deliver, closed, head not the last commit, base not the plan's: nothing is merged."""
        with self.assertRaises(ShipError) as caught:
            self.merge(sid="s9")
        self.assertIn("no plan in force", str(caught.exception))
        self.pr = {**self.pr, "state": "closed"}
        self.refused("merge-pr-closed")
        self.pr = {**self.pr, "state": "open", "head": {"sha": "f" * 40}}
        self.refused("merge-head-moved")
        self.pr = {**self.pr, "head": {"sha": self.sha}, "base": {"ref": "other"}}
        self.refused("merge-wrong-base: #7 goes into other, not main")
        self.port.write(lambda con, rec: tickets.save(con, {**tickets.latest(con, "s1"), "phase": "execute"}))
        self.pr = {**self.pr, "base": {"ref": "main"}}
        self.refused("merge-wrong-phase")

    def test_ac1_a_head_not_yet_the_last_commit_is_read_again_a_few_seconds_apart(self):
        """AC1: head not the plan's last commit: plan.merge reads the pull request again, a few seconds apart."""
        self.pr = {**self.pr, "head": {"sha": "f" * 40}}
        self.refused("merge-head-moved")
        self.assertEqual(self.calls.count(("GET", "repos/o/r/pulls/7")), 1 + len(ship.HEAD_WAITS))
        self.assertEqual([c.args[0] for c in self.pause.call_args_list], list(ship.HEAD_WAITS))
        self.assertTrue(all(w >= 1 for w in ship.HEAD_WAITS))

    def test_ac2_a_later_read_showing_the_last_commit_merges_at_it(self):
        """AC2: a later read shows the plan's last commit: merged at that commit, and the plan closes delivered."""
        self.pr = {**self.pr, "head": {"sha": "f" * 40}}
        self.pause.side_effect = lambda seconds: setattr(self, "pr", {**self.pr, "head": {"sha": self.sha}})
        text = self.merge()
        self.assertEqual(self.pause.call_count, 1)  # the first re-read already shows the last commit
        self.assertIn(("PUT", "repos/o/r/pulls/7/merge"), self.calls)
        self.assertIn(self.sha[:12], text)
        self.assertEqual((self.port.ticket("s1")["state"], self.port.ticket("s1")["closeReason"]), ("closed", "delivered"))

    def test_ac3_a_head_that_never_becomes_the_last_commit_is_refused_and_nothing_merges(self):
        """AC3: the head never becomes the plan's last commit: merge-head-moved as before; nothing is merged."""
        self.pr = {**self.pr, "head": {"sha": "f" * 40}}
        self.refused("merge-head-moved")
        self.assertEqual(self.pause.call_count, len(ship.HEAD_WAITS))
        self.assertFalse(self.merged())

    def test_ac4_the_waits_come_to_about_15_seconds_and_no_real_sleep_runs(self):
        """AC4: the waits add up to about 15 seconds; the tests record them through pause, so none really sleeps."""
        self.assertLessEqual(sum(ship.HEAD_WAITS), 15)
        self.pr = {**self.pr, "head": {"sha": "f" * 40}}
        self.refused("merge-head-moved")
        self.assertLessEqual(sum(c.args[0] for c in self.pause.call_args_list), 15)
        self.assertIs(ship.pause, self.pause)

    def test_ac6_a_parents_own_pull_request_merges_but_its_plan_stays_open(self):
        """AC6: an orchestra parent's PR merges the same way and its plan stays open; CI none merges, saying so. Its
        child is merged first (plan 191: the parent's own pull request merges after every child)."""
        def parent(con, rec):
            fresh = tickets.latest(con, "s1")
            tickets.save(con, {**fresh, "plan": {**fresh["plan"], "children": [{"name": "c"}]},
                               "crew": {"c": {"state": "accepted", "merged": {"sha": "c" * 40}}}})
        self.port.write(parent)
        self.runs = []
        text = self.merge()
        self.assertTrue(self.merged())
        self.assertIn("no CI ran", text)
        self.assertIn("orchestra", text)
        self.assertEqual(self.port.ticket("s1")["state"], "open")


if __name__ == "__main__":
    unittest.main()
